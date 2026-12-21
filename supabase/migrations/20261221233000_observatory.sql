begin;

alter table public.devices
  add column country text check (country ~ '^[A-Z]{2}$'),
  add column cpu integer check (cpu between 1 and 4096),
  add column gpu integer check (gpu between 0 and 128),
  add column ram integer check (ram between 1 and 65536),
  add column vram integer check (vram between 0 and 16384),
  add column shared_at timestamptz,
  add constraint complete_declaration check (
    (cpu is null and gpu is null and ram is null and vram is null and country is null and shared_at is null)
    or (cpu is not null and gpu is not null and ram is not null and vram is not null
        and (gpu > 0 or vram = 0) and shared_at is not null and not revoked)
  );
grant update (country,cpu,gpu,ram,vram) on public.devices to authenticated;

create function public.date_declaration() returns trigger
language plpgsql set search_path = '' as $$
begin
  if new.revoked or new.cpu is null then
    new.country := null;
    new.cpu := null;
    new.gpu := null;
    new.ram := null;
    new.vram := null;
    new.shared_at := null;
  else
    new.shared_at := coalesce(old.shared_at, now());
  end if;
  return new;
end;
$$;
revoke execute on function public.date_declaration() from public, anon, authenticated;
create trigger date_declaration before update on public.devices
for each row execute function public.date_declaration();

create function public.observatory() returns jsonb
language sql stable security definer set search_path = '' as $$
  with active as (
    select owner_id, country, cpu, gpu, ram, vram, (shared_at at time zone 'UTC')::date as day
    from public.devices where not revoked and shared_at is not null
  ), regions as (
    select country, count(*) as n from active where country is not null
    group by country having count(distinct owner_id) >= 3
  ), days as (
    select (now() at time zone 'UTC')::date - i as day from generate_series(0,6) i
  ), daily as (
    select day, count(owner_id) as n from days left join active using (day) group by day
  )
  select jsonb_build_object(
    'members', count(distinct owner_id), 'devices', count(*),
    'cpu', coalesce(sum(cpu),0), 'gpu', coalesce(sum(gpu),0),
    'ram', coalesce(sum(ram),0), 'vram', coalesce(sum(vram),0),
    'countries', coalesce((select jsonb_object_agg(country,n) from regions),'{}'),
    'history', (select jsonb_agg(daily order by day) from daily)
  ) from active;
$$;
revoke execute on function public.observatory() from public;
grant execute on function public.observatory() to anon, authenticated;

commit;
