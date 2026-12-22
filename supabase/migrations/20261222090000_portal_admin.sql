begin;

create table public.portal_suspensions (
  user_id uuid primary key references auth.users(id) on delete cascade,
  suspended_at timestamptz not null default now()
);
create table public.portal_events (
  id bigint generated always as identity primary key,
  occurred_at timestamptz not null default clock_timestamp(),
  action text not null check (action in ('login','suspend','restore','revoke')),
  actor uuid not null,
  target uuid not null,
  device_id uuid
);
create index portal_events_time on public.portal_events(occurred_at desc, id desc);
alter table public.portal_suspensions enable row level security;
alter table public.portal_events enable row level security;
revoke all on public.portal_suspensions,public.portal_events from public,anon,authenticated;

create function public.portal_suspended() returns boolean
language sql stable security definer set search_path = '' as $$
  select exists(select from public.portal_suspensions where user_id=auth.uid());
$$;
revoke execute on function public.portal_suspended from public,anon;
grant execute on function public.portal_suspended to authenticated;
create policy active_member on public.profiles as restrictive for all to authenticated
  using (not public.portal_suspended()) with check (not public.portal_suspended());
create policy active_owner on public.devices as restrictive for all to authenticated
  using (not public.portal_suspended()) with check (not public.portal_suspended());

-- register_windows is SECURITY DEFINER. Serialize all new associations with suspension.
create function public.guard_association() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  perform 1 from auth.users where id=new.owner_id for share;
  if exists(select from public.portal_suspensions where user_id=new.owner_id) then
    raise exception 'Account suspended' using errcode='42501';
  end if;
  return new;
end;
$$;
revoke execute on function public.guard_association from public,anon,authenticated;
create trigger guard_association before insert on public.devices
for each row execute function public.guard_association();

create function public.record_portal_login() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if new.last_sign_in_at is not null and
    (tg_op='INSERT' or new.last_sign_in_at is distinct from old.last_sign_in_at) then
    insert into public.portal_events(action,actor,target,occurred_at)
    values('login',new.id,new.id,new.last_sign_in_at);
  end if;
  return new;
end;
$$;
revoke execute on function public.record_portal_login from public,anon,authenticated;
create trigger record_portal_login after insert or update of last_sign_in_at on auth.users
for each row execute function public.record_portal_login();

create function public.require_portal_admin() returns void
language plpgsql security definer set search_path = '' as $$
begin
  if public.portal_suspended() or not exists (
    select from public.profiles where id=auth.uid() and role='admin'
  ) then raise exception 'Administrator required' using errcode='42501'; end if;
end;
$$;
revoke execute on function public.require_portal_admin from public,anon,authenticated;

create function public.portal_admin_action(operation text, account_id uuid, device_id uuid default null)
returns void language plpgsql security definer set search_path = '' as $$
begin
  perform public.require_portal_admin();
  perform 1 from auth.users where id=account_id for update;
  if not found or account_id=auth.uid() or exists(
    select from public.profiles where id=account_id and role='admin'
  ) then raise exception 'Invalid target'; end if;
  if operation='suspend' and device_id is null then
    insert into public.portal_suspensions(user_id) values(account_id);
    update public.devices set revoked=true where owner_id=account_id and not revoked;
  elsif operation='restore' and device_id is null then
    delete from public.portal_suspensions where user_id=account_id;
    if not found then raise exception 'Account not suspended'; end if;
  elsif operation='revoke' and device_id is not null then
    update public.devices set revoked=true
      where owner_id=account_id and id=device_id and not revoked;
    if not found then raise exception 'Active device not found'; end if;
  else raise exception 'Invalid action'; end if;
  insert into public.portal_events(action,actor,target,device_id)
  values(operation,auth.uid(),account_id,device_id);
end;
$$;
revoke execute on function public.portal_admin_action from public,anon;
grant execute on function public.portal_admin_action to authenticated;

create function public.portal_admin_overview(account_page integer, event_page integer, search_term text)
returns jsonb language plpgsql stable security definer set search_path = '' as $$
begin
  perform public.require_portal_admin();
  if account_page is null or event_page is null or account_page<0 or event_page<0
    or search_term is null or length(search_term)>160 then raise exception 'Invalid filter'; end if;
  return (
    with accounts as (
      select u.id,u.email,u.last_sign_in_at,p.nickname,p.role,s.suspended_at
      from auth.users u left join public.profiles p on p.id=u.id
      left join public.portal_suspensions s on s.user_id=u.id
      where search_term='' or strpos(lower(concat_ws(' ',u.email,p.nickname,u.id)),lower(search_term))>0
      order by u.created_at desc,u.id limit 11 offset account_page::bigint*10
    ), events as (
      select e.id,e.occurred_at,e.action,coalesce(a.email,e.actor::text) as actor,
        coalesce(t.email,e.target::text) as target,e.device_id
      from public.portal_events e
      left join auth.users a on a.id=e.actor left join auth.users t on t.id=e.target
      where e.occurred_at>now()-interval '30 days'
      order by e.occurred_at desc,e.id desc limit 21 offset event_page::bigint*20
    )
    select jsonb_build_object(
      'stats',public.observatory(),
      'total',(select count(*) from auth.users),
      'suspended',(select count(*) from public.portal_suspensions),
      'accounts',coalesce((select jsonb_agg(to_jsonb(a)||jsonb_build_object('devices',
        coalesce((select jsonb_agg(jsonb_build_object('id',d.id,'label',d.label,'windows',d.windows,
          'last_seen',d.last_seen,'revoked',d.revoked,'shared',d.shared_at is not null,
          'online',d.windows and d.shared_at is not null and d.last_seen>now()-interval '12 minutes')
          order by d.created_at desc) from public.devices d where d.owner_id=a.id),'[]'::jsonb)
      )) from accounts a),'[]'::jsonb),
      'events',coalesce((select jsonb_agg(e order by e.occurred_at desc,e.id desc) from events e),'[]'::jsonb)
    )
  );
end;
$$;
revoke execute on function public.portal_admin_overview from public,anon;
grant execute on function public.portal_admin_overview to authenticated;
commit;
