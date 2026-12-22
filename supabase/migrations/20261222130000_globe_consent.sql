begin;

alter table public.devices add column globe_visible boolean not null default false;
grant update (globe_visible) on public.devices to authenticated;

create function public.clear_globe_consent() returns trigger
language plpgsql set search_path = '' as $$
begin
  if new.revoked or new.cpu is null or new.country is null then
    new.globe_visible := false;
  end if;
  return new;
end;
$$;
revoke execute on function public.clear_globe_consent() from public, anon, authenticated;
create trigger clear_globe_consent before update on public.devices
for each row execute function public.clear_globe_consent();

create function public.globe_countries() returns text[]
language sql stable security definer set search_path = '' as $$
  select coalesce(array_agg(distinct country order by country), array[]::text[])
  from public.devices
  where globe_visible and not revoked and shared_at is not null and country is not null;
$$;
revoke execute on function public.globe_countries() from public;
grant execute on function public.globe_countries() to anon, authenticated;

commit;
