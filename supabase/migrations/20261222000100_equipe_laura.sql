create table public.laca_equipe (
  id uuid primary key references auth.users(id) on delete cascade,
  email text unique not null,
  permissoes text[] not null default '{}'
);
alter table public.laca_equipe enable row level security;
revoke all on public.laca_equipe from public, anon, authenticated;
grant select, insert, update on public.laca_equipe to service_role;

create table public.laca_conversas_finalizadas (
  id bigint generated always as identity primary key,
  estado jsonb not null
);
alter table public.laca_conversas_finalizadas enable row level security;
revoke all on public.laca_conversas_finalizadas from public, anon, authenticated;
grant select, insert on public.laca_conversas_finalizadas to service_role;

create function public.laca_finalizar() returns trigger language plpgsql set search_path='' as $$
begin
  if new.estado #>> '{atendimento,status}' in ('resolvida','encerrada')
     and new.estado is distinct from old.estado then
    insert into public.laca_conversas_finalizadas(estado) values(new.estado);
  end if;
  return new;
end $$;
create trigger laca_finalizar after update of estado on public.laca_chatbot_sessoes
for each row execute function public.laca_finalizar();
