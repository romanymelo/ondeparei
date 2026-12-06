"""Contrato com o Neon real: login, JWT, RLS e funções de neon/migracoes/001_marcacoes.sql.

Roda só com `uv run pytest -m neon` (precisa de NEON_AUTH_URL e NEON_DATA_API_URL no .env).
Cria 2 contas de teste (e-mails @example.com; o app não consegue apagar contas, então elas ficam no Neon Auth)
e apaga as marcações delas no fim.
"""

import uuid

import httpx
import pytest

from app.auth.client import InvalidCredentials, NeonAuth
from app.config import ConfigError, load_settings
from app.tracking.neon_repository import NeonTrackingRepository

pytestmark = pytest.mark.neon
PASSWORD = "Contrato-" + uuid.uuid4().hex


@pytest.fixture
async def world():
    try:
        settings = load_settings()
    except ConfigError:
        pytest.skip("NEON_AUTH_URL/NEON_DATA_API_URL ausentes no .env")
    async with httpx.AsyncClient(timeout=30) as http:
        auth = NeonAuth(http, settings.neon_auth_url, settings.neon_data_api_url)
        tag = uuid.uuid4().hex[:8]
        sessions = [await auth.sign_up(f"contrato-{tag}-{n}@example.com", PASSWORD, "Teste", str(n)) for n in (1, 2)]
        repos = [NeonTrackingRepository(http, settings.neon_data_api_url, s.access_token) for s in sessions]
        yield auth, sessions, repos
        for repo in repos:  # limpa as marcações de teste (a RLS só deixa apagar as próprias)
            for tab in ("watching", "want", "watched", "favorite"):
                for item in await repo.list_tab(tab):
                    await repo.save(item.tmdb_id, name=item.name, poster_path=None, status=None, favorite=False,
                                    remove=list(await repo.watched(item.tmdb_id)))


async def test_login_refresh_and_get_user(world):
    auth, (s1, _), _ = world
    assert s1.user.first_name == "Teste" and s1.user.email.endswith("@example.com")
    assert await auth.get_user(s1.access_token) == s1.user
    again = await auth.sign_in(s1.user.email, PASSWORD)
    assert again.user.id == s1.user.id
    assert (await auth.refresh(again.refresh_token)).user == s1.user
    with pytest.raises(InvalidCredentials):
        await auth.sign_in(s1.user.email, "errada-errada")


async def test_marks_are_isolated_by_account(world):
    _, _, (r1, r2) = world
    await r1.save(1396, name="Série A", poster_path=None, status="watching", favorite=True,
                  add=[(1, 1), (1, 2)], runtimes={(1, 1): 45, (1, 2): None})
    assert (await r1.marks(1396)).status == "watching"
    assert await r1.watched(1396) == frozenset({(1, 1), (1, 2)})
    assert await r1.counts() == {"watching": 1, "want": 0, "watched": 0, "favorite": 1}
    assert await r1.watch_time() == (2, 45)
    assert await r1.missing_runtimes() == {1396: {1}}
    await r1.set_runtimes(1396, {(1, 2): 50})
    assert await r1.watch_time() == (2, 95)
    assert (await r2.marks(1396)).status is None
    assert await r2.watched(1396) == frozenset() and await r2.counts() == {k: 0 for k in
                                                                         ("watching", "want", "watched", "favorite")}


async def test_sign_out_revokes_the_session(world):
    auth, (s1, _), _ = world
    await auth.sign_out(s1.refresh_token)
    from app.auth.client import InvalidSession
    with pytest.raises(InvalidSession):
        await auth.refresh(s1.refresh_token)
