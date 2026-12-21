begin;
alter table public.devices add column windows boolean not null default false, add column last_seen timestamptz;
create table public.windows_keys (
  digest bytea primary key,
  owner_id uuid not null,
  device_id uuid not null,
  expires timestamptz,
  foreign key (owner_id,device_id) references public.devices(owner_id,id) on delete cascade
);
alter table public.windows_keys enable row level security;
revoke all on public.windows_keys from public,anon,authenticated;

create function public.register_windows(device_name text, fingerprint text) returns uuid
language plpgsql security definer set search_path = '' as $$
declare
  member uuid := auth.uid();
  device uuid := gen_random_uuid();
begin
  if member is null or fingerprint !~ '^[0-9a-f]{64}$' then raise exception 'Invalid registration'; end if;
  insert into public.devices(owner_id,id,label,windows) values(member,device,device_name,true);
  insert into public.windows_keys values(decode(fingerprint,'hex'),member,device,now()+interval '10 minutes');
  return device;
end;
$$;
revoke execute on function public.register_windows from public,anon;
grant execute on function public.register_windows to authenticated;

create function public.windows_report(token text, replacement text default null,
  cores integer default null, cards integer default null, memory_gib integer default null, video_gib integer default null)
returns boolean language plpgsql security definer set search_path = '' as $$
declare
  k public.windows_keys;
begin
  if token is null or token !~ '^[0-9a-f]{64}$' then return false; end if;
  select * into k from public.windows_keys where digest=sha256(convert_to(token,'UTF8')) for update;
  if not found then return false; end if;
  if k.expires is not null then
    if k.expires <= now() or replacement is null or replacement !~ '^[0-9a-f]{64}$'
      or replacement=token or cores is null then return false; end if;
    update public.windows_keys set digest=sha256(convert_to(replacement,'UTF8')), expires=null where digest=k.digest;
  elsif replacement is not null then return false;
  end if;
  update public.devices set cpu=cores,gpu=cards,ram=memory_gib,vram=video_gib,
    last_seen=case when cores is not null then now() end
    where owner_id=k.owner_id and id=k.device_id and windows and not revoked;
  return found;
end;
$$;
revoke execute on function public.windows_report from public;
grant execute on function public.windows_report to anon,authenticated;

alter function public.observatory() rename to declaration_totals;
revoke execute on function public.declaration_totals from public,anon,authenticated;
create function public.observatory() returns jsonb
language sql stable security definer set search_path = '' as $$
  select public.declaration_totals() || jsonb_build_object('online',count(*))
  from public.devices where windows and not revoked and shared_at is not null
    and last_seen > now()-interval '12 minutes';
$$;
revoke execute on function public.observatory from public;
grant execute on function public.observatory to anon,authenticated;
commit;
