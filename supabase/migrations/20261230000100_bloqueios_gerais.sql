begin;
create table public.laca_bloqueios (
 cliente bigint not null check (cliente > 0),
 revisao integer not null check (revisao > 0),
 primary key (cliente, revisao),
 nome text not null, documento text, telefones text[] not null,
 chave text not null, ativo boolean not null, motivo text not null,
 observacao text not null, autor text not null,
 criado_em timestamptz not null default now(), ate date
);
alter table public.laca_bloqueios enable row level security;
create view public.laca_bloqueios_ativos with (security_invoker = true) as
 select * from (select distinct on (cliente) * from public.laca_bloqueios
 order by cliente, revisao desc) ultimo
 where ativo and (ate is null or ate >= (now() at time zone 'America/Sao_Paulo')::date);
revoke all on public.laca_bloqueios, public.laca_bloqueios_ativos from public, anon, authenticated, service_role;
grant select, insert on public.laca_bloqueios to service_role;
grant select on public.laca_bloqueios_ativos to service_role;
commit;
