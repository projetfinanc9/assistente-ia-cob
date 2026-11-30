alter table public.zenvia_envios_manuais
  add column if not exists dados_mensagem jsonb;
