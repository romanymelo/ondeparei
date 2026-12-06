# Migração do Supabase para o Neon

## Por quê
O plano gratuito do Supabase limita a conta do dono. O Neon (free) hospeda o banco e o login.

## Objetivos
- Banco e login no Neon (Postgres + Neon Auth/Managed Better Auth + Data API). O app continua só com `httpx`.
- As marcações da conta do dono (rsousamelo@gmail.com) são levadas ao Neon.
- Comportamento visível do app igual ao de hoje.

## Fora do escopo
- Migrar os outros usuários (decisão do dono). Senhas não migram: o dono se cadastra de novo no Neon com o mesmo e-mail.
- Dependência nova (nenhuma).

## Decisões (do dono)
- Caminho A: Neon Auth + Neon Data API. Projeto novo, região São Paulo.
- Dados: só a conta do dono.
- "Pode fazer o que achar melhor": as escolhas abaixo são minhas.

## Ambiente criado (sem segredos)
- Projeto Neon `icy-salad-79328864`, branch `br-shy-term-b6u97f4y`, banco `neondb`, Postgres 17, `aws-sa-east-1`.
- Auth: `https://ep-morning-lake-b6rqc9ca.neonauth.c-2.sa-east-1.aws.neon.tech/neondb/auth`
- Data API: `https://ep-morning-lake-b6rqc9ca.apirest.c-2.sa-east-1.aws.neon.tech/neondb/rest/v1`
- Trusted domain: `https://ondeparei-xi.vercel.app`; localhost permitido. Cadastro sem confirmação de e-mail; e-mails enviados pelo remetente compartilhado do Neon.

## Contrato verificado (sonda real)
- `POST {auth}/sign-up/email` (`email`, `password`, `name`; cabeçalho `Origin`) devolve `{token, user{id,...}}` e cookie de sessão.
- `GET {auth}/token` com o cookie devolve `{token: <JWT>}` (EdDSA, ~15 min). O `sub` do JWT é o id do usuário.
- O Data API aceita `Authorization: Bearer <JWT>` em `/rest/v1/...` e `/rpc/...`.

## Design
1. **Banco** (`neon/migracoes/001_marcacoes.sql`): mesmas tabelas e funções do Supabase, com `user_id text default auth.user_id()`, sem FK para `auth.users`, RLS por `auth.user_id()`, grants ao papel `authenticated`. O `supabase/migracoes/001` não muda.
2. **Marcações:** `SupabaseTrackingRepository` passa a ser `TrackingRepository` (PostgREST é igual): troca de cabeçalhos (sem `apikey`) e URL. Mesmo comportamento de erros.
3. **Login:** novo cliente `NeonAuth` em `app/auth/client.py` com a mesma interface pública (`sign_up`, `sign_in`, `refresh`, `get_user`, `sign_out`, `recover`, `update_password`, ...). A sessão do app guarda o token de sessão do Better Auth e o JWT; renovação = novo `GET /token`.
4. **Recuperação de senha:** a definir após sonda (link do e-mail, `request-password-reset` e `reset-password`). Provável fim do PKCE/`op_pkce`.
5. **Dados do dono:** script `app/importar_supabase.py` (uso único) lê do Supabase com a chave secreta e grava no Neon com o id novo do dono, via conexão SQL do Neon (string de conexão no `.env`, fora do git) ou Data API.
6. **Config:** variáveis `NEON_AUTH_URL`, `NEON_DATA_API_URL` (Vercel). `SUPABASE_*` ficam só até a validação.
7. **Ficha:** `PROJETO.md` atualizado (banco, serviços).

## Riscos / a verificar antes de implementar
- Fluxo exato do e-mail de recuperação e do link `/nova-senha`.
- Renovação do JWT sem a senha (cookie de sessão do Better Auth dura mais que o JWT).
- Limites do plano free do Neon (scale-to-zero: primeira consulta mais lenta).

## Como desfazer
O Supabase fica intacto até o dono validar. Reverter = voltar o commit e as variáveis da Vercel.

## Requisito x teste (resumo)
| Requisito | Teste |
|---|---|
| RLS isola contas | contrato `-m neon` com 2 usuários |
| Login/cadastro/sair | unitário com respx + contrato |
| Recuperação de senha | unitário + contrato |
| Marcações iguais ao Supabase | suíte atual com `SqliteStore` + contrato |
| Dados do dono migrados | conferência de contagens origem x destino |
