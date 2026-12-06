# Ficha do projeto

- **Nome:** OndeParei
- **Endereço publicado:** https://ondeparei-xi.vercel.app
- **Hospedagem:** Vercel (região São Paulo, gru1; publica a cada push no main)
- **Banco de dados:** Neon (Postgres 17, projeto `icy-salad-79328864`, branch `main`, banco `neondb`, região aws-sa-east-1, organização "Romany", plano free). Conta: a do dono.
- **Login:** Neon Auth (Managed Better Auth) no mesmo projeto Neon; Data API no mesmo projeto.
- **Repositório GitHub:** público
- **Serviços ligados:** TMDB (catálogo e disponibilidade), Neon (banco e login), Vercel. Supabase: desligado (migrado para o Neon em 2026-12, sem levar dados; variáveis removidas da Vercel; o projeto antigo fica pausado e pode ser apagado).
- **Observação:** variáveis na Vercel: `TMDB_TOKEN`, `NEON_AUTH_URL`, `NEON_DATA_API_URL`.
