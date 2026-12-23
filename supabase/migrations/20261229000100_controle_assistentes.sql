create table public.laca_assistentes_log (
 revisao integer primary key check (revisao > 0),
 criado_em timestamptz not null default now(),
 autor text not null,
 alvo integer not null check (alvo in (0,53,86,87,135)),
 modo text not null check (modo in ('teste','producao','desativado')),
 modos jsonb not null check (jsonb_typeof(modos) = 'object')
);
alter table public.laca_assistentes_log enable row level security;
revoke all on public.laca_assistentes_log from public, anon, authenticated, service_role;
grant select, insert on public.laca_assistentes_log to service_role;
