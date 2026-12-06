# Plano: migração para o Neon

Spec: `docs/superpowers/specs/2026-12-06-migracao-neon-design.md`. Cada passo termina com `uv run pytest -q` verde.

1. Banco do Neon criado e migração aplicada → verificar: RLS isola duas contas via Data API (feito, sonda real).
2. `NeonAuth` em `app/auth/client.py` (testes respx primeiro) → verificar: `tests/test_auth_client.py`.
   - Sessão: `access_token` = JWT do `GET /token`; `refresh_token` = valor do cookie `__Secure-neon-auth.session_token`.
   - `get_user` valida o JWT chamando `rpc/app_user_id` no Data API (quem valida a assinatura é o Neon).
3. Recuperação de senha sem PKCE: `recover(email, redirect_to)` + `reset_password(token, senha)`; `/nova-senha?token=` → verificar: `tests/test_auth_routes.py`.
4. `SupabaseTrackingRepository` → `NeonTrackingRepository` (sem `apikey`) → verificar: `tests/test_neon_repository.py`.
5. Config e `main.py`: `NEON_AUTH_URL`, `NEON_DATA_API_URL` → verificar: `tests/test_config.py`, `tests/test_app.py`.
6. Teste de contrato `-m neon` (2 usuários, RLS) → verificar: `uv run pytest -m neon`.
7. Importação da conta do dono (`app/importar_neon.py`) → verificar: contagens origem x destino.
8. README, PROJETO.md, CLAUDE.md, Vercel (variáveis) → verificar: deploy e login real.
