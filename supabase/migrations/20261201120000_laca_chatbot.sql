create table if not exists public.laca_chatbot_sessoes (
  id text primary key,
  estado jsonb not null default '{}'::jsonb,
  revisao integer not null check (revisao > 0),
  expira_em timestamptz not null,
  ocupado_ate timestamptz not null
);

create table if not exists public.laca_chatbot_eventos (
  id text primary key,
  criado_em timestamptz not null default now()
);

alter table public.laca_chatbot_sessoes enable row level security;
alter table public.laca_chatbot_eventos enable row level security;
revoke all on public.laca_chatbot_sessoes, public.laca_chatbot_eventos from public, anon, authenticated;
grant select, insert, update, delete on public.laca_chatbot_sessoes to service_role;
grant select, insert, delete on public.laca_chatbot_eventos to service_role;
