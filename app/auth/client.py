"""Cliente do login do Neon Auth (Managed Better Auth), só com httpx.

A sessão do app guarda o JWT (access_token, ~15 min, vale no Data API) e o cookie de sessão do Better Auth
(refresh_token, 7 dias), que é trocado por um JWT novo em GET /token."""

import base64
import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx


@dataclass(frozen=True)
class User:
    id: str
    email: str
    first_name: str
    last_name: str


@dataclass(frozen=True)
class Session:
    access_token: str
    refresh_token: str
    expires_at: int  # epoch em segundos
    user: User


class AuthError(Exception):
    """Falha numa operação de conta."""


class InvalidCredentials(AuthError):
    pass


class EmailTaken(AuthError):
    pass


class WeakPassword(AuthError):
    pass


class RateLimited(AuthError):
    pass


class AuthUnavailable(AuthError):
    """Neon fora do ar, com erro interno ou resposta que não é JSON."""


class InvalidRecoveryLink(AuthError):
    pass


class ConfirmationRequired(AuthError):
    """O cadastro funcionou, mas o Neon Auth exige confirmar o e-mail antes de entrar."""


class InvalidEmail(AuthError):
    pass


class InvalidSession(AuthError):
    """Token de acesso ou de renovação recusado: a pessoa precisa entrar de novo."""


SESSION_COOKIE = "__Secure-neon-auth.session_token"

_BY_CODE = {
    "INVALID_EMAIL_OR_PASSWORD": InvalidCredentials,
    "PASSWORD_TOO_SHORT": WeakPassword,
    "PASSWORD_TOO_LONG": WeakPassword,
    "VALIDATION_ERROR": InvalidEmail,
    "INVALID_EMAIL": InvalidEmail,
    "INVALID_TOKEN": InvalidRecoveryLink,
    "TOKEN_EXPIRED": InvalidRecoveryLink,
}


def _claims(jwt: str) -> dict[str, Any]:
    try:
        payload = jwt.split(".")[1]
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (IndexError, ValueError):
        raise InvalidSession("jwt ilegível") from None
    if not isinstance(data, dict) or not data.get("sub"):
        raise InvalidSession("jwt sem sub")
    return data


def _user(claims: dict[str, Any]) -> User:
    first, _, last = (claims.get("name") or "").partition(" ")
    return User(claims["sub"], claims.get("email") or "", first, last)


def _cookie_value(response: httpx.Response) -> str | None:
    prefix = f"{SESSION_COOKIE}="
    for header in response.headers.get_list("set-cookie"):
        if header.startswith(prefix):
            return header[len(prefix):].split(";", 1)[0]
    return None


class NeonAuth:
    def __init__(self, http: httpx.AsyncClient, auth_url: str, data_api_url: str) -> None:
        self._http = http
        self._auth = auth_url.rstrip("/")
        parts = urlsplit(self._auth)
        self._origin = f"{parts.scheme}://{parts.netloc}"  # o Better Auth exige Origin; o do próprio servidor é aceito
        self._data = data_api_url.rstrip("/")

    async def _call(self, method: str, url: str, *, json: Any = None, cookie: str | None = None,
                    bearer: str | None = None, session_call: bool = False) -> httpx.Response:
        """Faz a chamada e traduz os erros. `session_call`: 400/401/403 querem dizer sessão inválida."""
        headers = {"Origin": self._origin}
        if cookie:
            headers["Cookie"] = f"{SESSION_COOKIE}={cookie}"
        if bearer:
            headers["Authorization"] = f"Bearer {bearer}"
        try:
            response = await self._http.request(method, url, json=json, headers=headers)
        except httpx.HTTPError as exc:
            raise AuthUnavailable(str(exc)) from exc
        if response.is_success:
            return response
        try:
            data = response.json()
        except ValueError:
            data = None
        code = data.get("code") if isinstance(data, dict) else None
        if response.status_code == 429:
            raise RateLimited(code or "429")
        if response.status_code >= 500 or response.status_code == 404:
            raise AuthUnavailable(f"{response.status_code} {code or ''}")
        if session_call and response.status_code in (400, 401, 403):
            raise InvalidSession(code or str(response.status_code))
        if code and code.startswith("USER_ALREADY_EXISTS"):
            raise EmailTaken(code)
        raise _BY_CODE.get(code, AuthError)(code or str(response.status_code))

    @staticmethod
    def _json(response: httpx.Response) -> Any:
        try:
            return response.json()
        except ValueError as exc:
            raise AuthUnavailable(f"resposta não é JSON ({response.status_code})") from exc

    async def _session(self, cookie: str) -> Session:
        """Troca o cookie de sessão por um JWT novo; o Neon pode girar o cookie na resposta."""
        response = await self._call("GET", f"{self._auth}/token", cookie=cookie, session_call=True)
        jwt = self._json(response).get("token") or ""
        claims = _claims(jwt)
        return Session(jwt, _cookie_value(response) or cookie, int(claims.get("exp") or 0), _user(claims))

    async def _entry(self, path: str, payload: dict) -> Session:
        response = await self._call("POST", f"{self._auth}{path}", json=payload)
        self._json(response)
        cookie = _cookie_value(response)
        if cookie is None:
            raise ConfirmationRequired("cadastro sem sessão: o projeto pede confirmação de e-mail")
        return await self._session(cookie)

    async def sign_up(self, email: str, password: str, first_name: str, last_name: str) -> Session:
        name = f"{first_name} {last_name}".strip()
        return await self._entry("/sign-up/email", {"email": email, "password": password, "name": name})

    async def sign_in(self, email: str, password: str) -> Session:
        return await self._entry("/sign-in/email", {"email": email, "password": password})

    async def refresh(self, refresh_token: str) -> Session:
        return await self._session(refresh_token)

    async def get_user(self, access_token: str) -> User:
        """Quem confere a assinatura do JWT é o Data API do Neon: ele devolve o `sub` que aceitou."""
        claims = _claims(access_token)
        response = await self._call("POST", f"{self._data}/rpc/app_user_id", json={}, bearer=access_token,
                                    session_call=True)
        if self._json(response) != claims["sub"]:
            raise InvalidSession("sub diferente")
        return _user(claims)

    async def sign_out(self, refresh_token: str) -> None:
        await self._call("POST", f"{self._auth}/sign-out", json={}, cookie=refresh_token, session_call=True)

    async def recover(self, email: str, redirect_to: str | None = None) -> None:
        """Envia o e-mail de recuperação; o link volta para `redirect_to?token=...`."""
        body: dict = {"email": email}
        if redirect_to:
            body["redirectTo"] = redirect_to
        await self._call("POST", f"{self._auth}/request-password-reset", json=body)

    async def reset_password(self, token: str, password: str) -> None:
        await self._call("POST", f"{self._auth}/reset-password", json={"newPassword": password, "token": token})


def admin_headers(secret_key: str) -> dict[str, str]:
    """Cabeçalhos da chave secreta (só importação e testes de contrato).
    As chaves novas (sb_secret_...) vão só no apikey; as antigas (JWT service_role), também como Bearer."""
    headers = {"apikey": secret_key}
    if not secret_key.startswith("sb_secret_"):
        headers["Authorization"] = f"Bearer {secret_key}"
    return headers
