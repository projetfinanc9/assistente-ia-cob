alter table public.zenvia_envios_manuais
  add column if not exists resposta_automatica text,
  add column if not exists aviso_recebido_id text,
  add column if not exists aviso_status text,
  add column if not exists aviso_em timestamptz;

create table if not exists public.zenvia_respostas_manuais (
  id text primary key,
  lote_id uuid not null,
  cliente_id text not null,
  recebido_em timestamptz not null,
  texto text,
  foreign key (lote_id, cliente_id)
    references public.zenvia_envios_manuais (lote_id, cliente_id)
);

create index if not exists zenvia_respostas_manuais_historico
  on public.zenvia_respostas_manuais (lote_id, cliente_id, recebido_em desc);

create index if not exists zenvia_envios_manuais_remetente_destino
  on public.zenvia_envios_manuais (remetente, (dados_mensagem->>'telefone'), criado_em desc)
  where status = 'aceito';

create index if not exists zenvia_envios_manuais_mensagem
  on public.zenvia_envios_manuais (mensagem_id)
  where status = 'aceito' and mensagem_id is not null;

alter table public.zenvia_respostas_manuais enable row level security;
revoke all on public.zenvia_respostas_manuais from public, anon, authenticated;
grant select, insert on public.zenvia_respostas_manuais to service_role;
