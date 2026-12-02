create table public.zenvia_agendamentos (
  id uuid primary key,
  agendado_em timestamptz not null,
  instancia text not null,
  lote jsonb not null,
  quantidade integer not null check (quantidade > 0),
  nome_modelo text not null,
  status text not null default 'pendente'
    check (status in ('pendente', 'processando', 'concluido', 'cancelado', 'expirado', 'conferir')),
  iniciado_em timestamptz,
  resumo jsonb
);

alter table public.zenvia_agendamentos enable row level security;
revoke all on public.zenvia_agendamentos from public, anon, authenticated;
grant select, insert, update on public.zenvia_agendamentos to service_role;
create index zenvia_agendamentos_pendentes on public.zenvia_agendamentos (agendado_em)
  where status = 'pendente';

create function public.zenvia_reservar_agendamento()
returns setof public.zenvia_agendamentos
language plpgsql set search_path = ''
as $$
begin
  if not pg_try_advisory_xact_lock(41416) then
    return;
  end if;

  update public.zenvia_agendamentos
     set status = 'conferir'
   where status = 'processando' and iniciado_em < now() - interval '30 minutes';

  if exists (
    select 1 from public.zenvia_agendamentos where status = 'processando'
  ) then
    return;
  end if;

  return query
    with candidato as (
      select id from public.zenvia_agendamentos
      where status = 'pendente' and agendado_em <= now()
      order by agendado_em, id limit 1 for update skip locked
    )
    update public.zenvia_agendamentos a
    set status = 'processando', iniciado_em = now()
    from candidato where a.id = candidato.id
    returning a.*;
end;
$$;
revoke all on function public.zenvia_reservar_agendamento() from public, anon, authenticated;
grant execute on function public.zenvia_reservar_agendamento() to service_role;

-- O Cron consulta apenas a fila. Sem os dois segredos no Vault ou sem
-- trabalho pendente, nenhuma chamada HTTP é feita.
create extension if not exists pg_cron;
create extension if not exists pg_net;

select cron.schedule('zenvia-agendamentos', '* * * * *', $job$
  select net.http_post(
    url := configuracao.alvo,
    headers := jsonb_build_object('X-Zenvia-Agendamento-Key', configuracao.chave),
    body := '{}'::jsonb,
    timeout_milliseconds := 60000
  )
  from (
    select max(decrypted_secret) filter (where name = 'zenvia_agendamento_url') as alvo,
           max(decrypted_secret) filter (where name = 'zenvia_agendamento_chave') as chave
    from vault.decrypted_secrets
    where name in ('zenvia_agendamento_url', 'zenvia_agendamento_chave')
  ) configuracao
  where configuracao.alvo like 'https://%/zenvia/cobranca-manual/agendamentos/processar'
    and length(configuracao.chave) >= 32
    and (
      exists (
        select 1 from public.zenvia_agendamentos
        where status = 'pendente' and agendado_em <= now()
      ) or exists (
        select 1 from public.zenvia_agendamentos
        where status = 'processando' and iniciado_em < now() - interval '30 minutes'
      )
    )
    and not exists (
      select 1 from public.zenvia_agendamentos
      where status = 'processando' and iniciado_em >= now() - interval '30 minutes'
    );
$job$);
