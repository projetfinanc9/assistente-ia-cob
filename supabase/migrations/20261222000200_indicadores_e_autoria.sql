alter table public.zenvia_agendamentos add column criado_por text;
alter table public.zenvia_envios_manuais add column criado_por text;
alter table public.zenvia_envios_manuais add column agendado boolean;

create function public.laca_indicadores() returns jsonb
language sql stable set search_path = '' as $$
  with limites as (
    select date_trunc('day', now() at time zone 'America/Sao_Paulo')
      at time zone 'America/Sao_Paulo' as inicio
  ), atuais as (
    select estado->'atendimento' as chat from public.laca_chatbot_sessoes
    where estado ? 'atendimento'
  ), concluidas as (
    select estado->'atendimento' as chat from public.laca_conversas_finalizadas
  ), amostra as (
    select chat from atuais
    union all
    select chat from concluidas
  )
  select jsonb_build_object(
    'fila', coalesce((select jsonb_agg(chat->>'chamado_id') from atuais
        where chat->>'status'='aguardando'), '[]'::jsonb),
    'resolvidas', (select count(*) from concluidas, limites
        where chat->>'status'='resolvida' and (chat->>'atualizado_em')::timestamptz >= inicio),
    'espera', (select round(avg(extract(epoch from
        ((chat->>'assumido_em')::timestamptz - (chat->>'transferido_em')::timestamptz))))
        from amostra, limites where chat->>'status' in ('em_atendimento','encerrada')
        and (chat->>'assumido_em')::timestamptz >= inicio and chat ? 'transferido_em')
  )
$$;
revoke all on function public.laca_indicadores() from public, anon, authenticated;
grant execute on function public.laca_indicadores() to service_role;
