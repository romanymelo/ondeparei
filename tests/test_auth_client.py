import base64
import json

import httpx
import pytest
import respx

from app.auth.client import (AuthUnavailable, ConfirmationRequired, EmailTaken, InvalidCredentials,
                             InvalidEmail, InvalidRecoveryLink, InvalidSession, NeonAuth, RateLimited, Session,
                             User, WeakPassword)

AUTH = "https://ep-x.neonauth.c-2.sa-east-1.aws.neon.tech/neondb/auth"
DATA = "https://ep-x.apirest.c-2.sa-east-1.aws.neon.tech/neondb/rest/v1"
COOKIE = "__Secure-neon-auth.session_token"
USER = User("u-1", "eu@x.com", "Romany", "Melo")


def make_jwt(sub="u-1", exp=2000000000, name="Romany Melo", email="eu@x.com") -> str:
    payload = base64.urlsafe_b64encode(json.dumps(
        {"sub": sub, "id": sub, "exp": exp, "name": name, "email": email}).encode()).decode().rstrip("=")
    return f"h.{payload}.s"


JWT = make_jwt()
SESSION = Session(JWT, "sess.sig%3D", 2000000000, USER)
SET_COOKIE = f"{COOKIE}=sess.sig%3D; Max-Age=604800; Path=/; HttpOnly; Secure; SameSite=None; Partitioned"


@pytest.fixture
async def auth():
    async with httpx.AsyncClient(timeout=10) as http:
        yield NeonAuth(http, AUTH, DATA)


@pytest.fixture
def mock():
    with respx.mock(assert_all_called=False) as m:
        yield m


def body(route):
    return json.loads(route.calls.last.request.content)


def sign_in_ok(mock, path="/sign-in/email"):
    mock.post(f"{AUTH}{path}").respond(json={"token": "raw", "user": {}}, headers={"set-cookie": SET_COOKIE})
    return mock.get(f"{AUTH}/token").respond(json={"token": JWT})


async def test_sign_up_sends_full_name_and_returns_session(auth, mock):
    route = mock.post(f"{AUTH}/sign-up/email").respond(json={"token": "raw", "user": {}},
                                                       headers={"set-cookie": SET_COOKIE})
    token = mock.get(f"{AUTH}/token").respond(json={"token": JWT})
    assert await auth.sign_up("eu@x.com", "segredo123", "Romany", "Melo") == SESSION
    assert body(route) == {"email": "eu@x.com", "password": "segredo123", "name": "Romany Melo"}
    assert token.calls.last.request.headers["cookie"] == f"{COOKIE}=sess.sig%3D"
    assert route.calls.last.request.headers["origin"] == "https://ep-x.neonauth.c-2.sa-east-1.aws.neon.tech"


async def test_sign_in_returns_session_from_jwt_claims(auth, mock):
    sign_in_ok(mock)
    assert await auth.sign_in("eu@x.com", "segredo123") == SESSION


async def test_user_without_last_name(auth, mock):
    mock.post(f"{AUTH}/sign-in/email").respond(json={}, headers={"set-cookie": SET_COOKIE})
    mock.get(f"{AUTH}/token").respond(json={"token": make_jwt(name="Romany")})
    assert (await auth.sign_in("eu@x.com", "x")).user == User("u-1", "eu@x.com", "Romany", "")


@pytest.mark.parametrize(("status", "payload", "error"), [
    (401, {"code": "INVALID_EMAIL_OR_PASSWORD"}, InvalidCredentials),
    (422, {"code": "USER_ALREADY_EXISTS_USE_ANOTHER_EMAIL"}, EmailTaken),
    (422, {"code": "USER_ALREADY_EXISTS"}, EmailTaken),
    (400, {"code": "PASSWORD_TOO_SHORT"}, WeakPassword),
    (400, {"code": "VALIDATION_ERROR"}, InvalidEmail),
    (429, {"code": "RATE_LIMIT"}, RateLimited),
    (503, {}, AuthUnavailable),
])
async def test_errors_are_translated(auth, mock, status, payload, error):
    mock.post(f"{AUTH}/sign-up/email").respond(status, json=payload)
    mock.post(f"{AUTH}/sign-in/email").respond(status, json=payload)
    with pytest.raises(error):
        await auth.sign_up("eu@x.com", "segredo123", "Romany", "Melo")
    with pytest.raises(error):
        await auth.sign_in("eu@x.com", "segredo123")


async def test_network_error_and_non_json_are_unavailable(auth, mock):
    mock.post(f"{AUTH}/sign-in/email").mock(side_effect=httpx.ConnectError("fora"))
    with pytest.raises(AuthUnavailable):
        await auth.sign_in("eu@x.com", "x")
    mock.post(f"{AUTH}/sign-up/email").respond(200, content=b"<html>")
    with pytest.raises(AuthUnavailable):
        await auth.sign_up("eu@x.com", "segredo123", "R", "M")


async def test_sign_up_without_session_cookie_means_confirmation_required(auth, mock):
    mock.post(f"{AUTH}/sign-up/email").respond(json={"token": None, "user": {}})
    with pytest.raises(ConfirmationRequired):
        await auth.sign_up("eu@x.com", "segredo123", "R", "M")


async def test_refresh_gets_new_jwt_with_the_session_cookie(auth, mock):
    route = mock.get(f"{AUTH}/token").respond(json={"token": JWT})
    assert await auth.refresh("sess.sig%3D") == SESSION
    assert route.calls.last.request.headers["cookie"] == f"{COOKIE}=sess.sig%3D"


async def test_refresh_keeps_a_rotated_session_cookie(auth, mock):
    mock.get(f"{AUTH}/token").respond(json={"token": JWT},
                                      headers={"set-cookie": SET_COOKIE.replace("sess.sig%3D", "novo.sig%3D")})
    assert (await auth.refresh("sess.sig%3D")).refresh_token == "novo.sig%3D"


@pytest.mark.parametrize("status", [400, 401, 403])
async def test_refused_refresh_is_invalid_session(auth, mock, status):
    mock.get(f"{AUTH}/token").respond(status, json={"code": "UNAUTHORIZED"})
    with pytest.raises(InvalidSession):
        await auth.refresh("velho")


async def test_get_user_validates_jwt_in_the_data_api(auth, mock):
    route = mock.post(f"{DATA}/rpc/app_user_id").respond(json="u-1")
    assert await auth.get_user(JWT) == USER
    assert route.calls.last.request.headers["authorization"] == f"Bearer {JWT}"


@pytest.mark.parametrize("status", [400, 401, 403])
async def test_get_user_refused_token_is_invalid_session(auth, mock, status):
    mock.post(f"{DATA}/rpc/app_user_id").respond(status, json={"message": "JWT expired"})
    with pytest.raises(InvalidSession):
        await auth.get_user(JWT)


async def test_get_user_with_other_sub_or_data_api_down(auth, mock):
    mock.post(f"{DATA}/rpc/app_user_id").respond(json="outra-pessoa")
    with pytest.raises(InvalidSession):
        await auth.get_user(JWT)
    mock.post(f"{DATA}/rpc/app_user_id").respond(503)
    with pytest.raises(AuthUnavailable):
        await auth.get_user(JWT)
    mock.post(f"{DATA}/rpc/app_user_id").respond(404, json={"code": "PGRST202"})
    with pytest.raises(AuthUnavailable):  # SQL não aplicado: não é erro de quem entrou
        await auth.get_user(JWT)


async def test_get_user_with_garbage_token_is_invalid_session(auth, mock):
    mock.post(f"{DATA}/rpc/app_user_id").respond(json="u-1")
    with pytest.raises(InvalidSession):
        await auth.get_user("lixo")


async def test_recover_posts_email_and_redirect(auth, mock):
    route = mock.post(f"{AUTH}/request-password-reset").respond(json={"status": True})
    await auth.recover("eu@x.com", "http://localhost:8000/nova-senha")
    assert body(route) == {"email": "eu@x.com", "redirectTo": "http://localhost:8000/nova-senha"}


async def test_reset_password_posts_token_and_translates_errors(auth, mock):
    route = mock.post(f"{AUTH}/reset-password").respond(json={"status": True})
    await auth.reset_password("tk", "nova-senha-1")
    assert body(route) == {"newPassword": "nova-senha-1", "token": "tk"}
    mock.post(f"{AUTH}/reset-password").respond(400, json={"code": "INVALID_TOKEN"})
    with pytest.raises(InvalidRecoveryLink):
        await auth.reset_password("tk", "nova-senha-1")
    mock.post(f"{AUTH}/reset-password").respond(400, json={"code": "PASSWORD_TOO_SHORT"})
    with pytest.raises(WeakPassword):
        await auth.reset_password("tk", "x")


async def test_sign_out_posts_with_the_session_cookie(auth, mock):
    route = mock.post(f"{AUTH}/sign-out").respond(json={"success": True})
    await auth.sign_out("sess.sig%3D")
    assert route.calls.last.request.headers["cookie"] == f"{COOKIE}=sess.sig%3D"
