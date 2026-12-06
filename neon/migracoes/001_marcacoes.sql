-- OndeParei no Neon: marcações por conta (equivale ao supabase/migracoes/001).
-- Rodar uma vez no SQL Editor do Neon (ou via MCP). user_id é text: é o id do Neon Auth.
-- auth.user_id() não é usável aqui (schema auth sem permissão para o papel authenticated): usamos o sub do JWT.
-- Cada pessoa só lê e grava as próprias linhas (RLS com public.app_user_id()).

create or replace function public.app_user_id() returns text
language sql stable set search_path = ''
as $$ select nullif(current_setting('request.jwt.claims', true), '')::json ->> 'sub' $$;
grant execute on function public.app_user_id() to authenticated;

create table public.series_tracking (
    user_id     text not null default public.app_user_id(),
    tmdb_id     integer not null,
    status      text check (status in ('want', 'watching', 'watched')),  -- null = sem status
    favorite    boolean not null default false,
    name        text not null,
    poster_path text,
    updated_at  timestamptz not null default now(),
    primary key (user_id, tmdb_id)
);

create table public.watched_episodes (
    user_id    text not null default public.app_user_id(),
    tmdb_id    integer not null,
    season     integer not null,
    episode    integer not null,
    watched_at timestamptz not null default now(),
    runtime    integer,  -- minutos; null = ainda não conhecida
    primary key (user_id, tmdb_id, season, episode)
);

alter table public.series_tracking enable row level security;
alter table public.watched_episodes enable row level security;

create policy "cada um com as suas" on public.series_tracking
    for all to authenticated
    using (user_id = (select public.app_user_id())) with check (user_id = (select public.app_user_id()));

create policy "cada um com os seus" on public.watched_episodes
    for all to authenticated
    using (user_id = (select public.app_user_id())) with check (user_id = (select public.app_user_id()));

-- (o Neon não tem o papel anon: nada a revogar)
grant select, insert, update, delete on public.series_tracking, public.watched_episodes to authenticated;
grant usage on schema public to authenticated;


-- Uma ação inteira (episódios, status, favorito e snapshot) numa transação só.
create or replace function public.save_tracking(
    p_tmdb_id integer, p_name text, p_poster_path text, p_status text, p_favorite boolean,
    p_add jsonb default '[]'::jsonb, p_remove jsonb default '[]'::jsonb
) returns void
language plpgsql security invoker set search_path = ''
as $$
declare
    uid text := public.app_user_id();
begin
    if uid is null then
        raise exception 'sem sessão' using errcode = '28000';
    end if;

    insert into public.watched_episodes (user_id, tmdb_id, season, episode, runtime)
    select uid, p_tmdb_id, (e ->> 'season')::integer, (e ->> 'episode')::integer, (e ->> 'runtime')::integer
    from jsonb_array_elements(coalesce(p_add, '[]'::jsonb)) as e
    on conflict do nothing;

    delete from public.watched_episodes as w
    using jsonb_array_elements(coalesce(p_remove, '[]'::jsonb)) as e
    where w.user_id = uid and w.tmdb_id = p_tmdb_id
      and w.season = (e ->> 'season')::integer and w.episode = (e ->> 'episode')::integer;

    insert into public.series_tracking (user_id, tmdb_id, status, favorite, name, poster_path, updated_at)
    values (uid, p_tmdb_id, p_status, p_favorite, p_name, p_poster_path, now())
    on conflict (user_id, tmdb_id) do update
        set status = excluded.status, favorite = excluded.favorite, name = excluded.name,
            poster_path = excluded.poster_path, updated_at = excluded.updated_at;

    -- sem status, sem favorito e sem episódios: a linha some
    delete from public.series_tracking as s
    where s.user_id = uid and s.tmdb_id = p_tmdb_id and s.status is null and not s.favorite
      and not exists (select 1 from public.watched_episodes as w where w.user_id = uid and w.tmdb_id = p_tmdb_id);
end;
$$;

create or replace function public.tracking_counts() returns json
language sql stable security invoker set search_path = ''
as $$
    select json_build_object(
        'watching', count(*) filter (where status = 'watching'),
        'want', count(*) filter (where status = 'want'),
        'watched', count(*) filter (where status = 'watched'),
        'favorite', count(*) filter (where favorite))
    from public.series_tracking
    where user_id = (select public.app_user_id());
$$;

create or replace function public.watch_time() returns json
language sql stable security invoker set search_path = ''
as $$
    select json_build_object('episodes', count(*), 'minutes', coalesce(sum(runtime), 0))
    from public.watched_episodes
    where user_id = (select public.app_user_id());
$$;

create or replace function public.missing_runtimes() returns json
language sql stable security invoker set search_path = ''
as $$
    select coalesce(json_agg(json_build_object('tmdb_id', t.tmdb_id, 'season', t.season)), '[]'::json)
    from (select distinct tmdb_id, season
          from public.watched_episodes
          where user_id = (select public.app_user_id()) and runtime is null) as t;
$$;

-- Só preenche durações ainda desconhecidas.
create or replace function public.set_runtimes(p_tmdb_id integer, p_runtimes jsonb) returns void
language sql security invoker set search_path = ''
as $$
    update public.watched_episodes as w
    set runtime = (e ->> 'runtime')::integer
    from jsonb_array_elements(coalesce(p_runtimes, '[]'::jsonb)) as e
    where w.user_id = (select public.app_user_id()) and w.tmdb_id = p_tmdb_id and w.runtime is null
      and w.season = (e ->> 'season')::integer and w.episode = (e ->> 'episode')::integer;
$$;

revoke execute on function public.save_tracking(integer, text, text, text, boolean, jsonb, jsonb),
    public.tracking_counts(), public.watch_time(), public.missing_runtimes(), public.set_runtimes(integer, jsonb)
    from public;
grant execute on function public.save_tracking(integer, text, text, text, boolean, jsonb, jsonb),
    public.tracking_counts(), public.watch_time(), public.missing_runtimes(), public.set_runtimes(integer, jsonb)
    to authenticated;
