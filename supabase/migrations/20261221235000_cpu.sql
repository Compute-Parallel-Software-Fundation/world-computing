begin;
create table public.cpu_batches (
  batch integer primary key check (batch between 0 and 3),
  expected integer not null,
  holder bytea references public.windows_keys(digest) on delete set null,
  ticket uuid unique,
  deadline timestamptz,
  verified boolean not null default false
);
alter table public.cpu_batches enable row level security;
revoke all on public.cpu_batches from public,anon,authenticated;
insert into public.cpu_batches(batch,expected) values (0,22044),(1,19494),(2,18700),(3,18260);

create function public.cpu_job(token text, action text, lease uuid default null, answer integer default null)
returns text language plpgsql security definer set search_path = '' as $$
declare
  key_hash bytea;
  job public.cpu_batches;
begin
  if token is null or token !~ '^[0-9a-f]{64}$' then return 'denied'; end if;
  select k.digest into key_hash from public.windows_keys k
    join public.devices d on d.owner_id=k.owner_id and d.id=k.device_id
    where k.digest=sha256(convert_to(token,'UTF8')) and k.expires is null
      and d.windows and not d.revoked and d.shared_at is not null
      and d.last_seen > clock_timestamp()-interval '12 minutes' for update of k,d;
  if not found then return 'denied'; end if;
  if action='consent_one' then
    if exists (select from public.cpu_batches where holder=key_hash and deadline>clock_timestamp()) then return 'busy'; end if;
    select * into job from public.cpu_batches where not verified
      and (deadline is null or deadline<=clock_timestamp()) order by batch limit 1 for update skip locked;
    if not found then return 'empty'; end if;
    update public.cpu_batches set holder=key_hash, ticket=gen_random_uuid(), deadline=clock_timestamp()+interval '60 seconds'
      where batch=job.batch returning * into job;
    return job.batch::text || ':' || job.ticket::text;
  end if;
  select * into job from public.cpu_batches where ticket=lease and holder=key_hash
    and not verified for update;
  if not found or job.deadline<=clock_timestamp() then return 'denied'; end if;
  if action='submit' and answer=job.expected then
    update public.cpu_batches set verified=true,holder=null,ticket=null,deadline=null where batch=job.batch;
    return 'verified';
  end if;
  if action in ('cancel','submit') then
    update public.cpu_batches set holder=null,ticket=null,deadline=null where batch=job.batch;
    if action='cancel' then return 'cancelled'; end if;
  end if;
  return 'denied';
end;
$$;
revoke execute on function public.cpu_job from public;
grant execute on function public.cpu_job to anon,authenticated;

alter function public.observatory() rename to windows_totals;
revoke execute on function public.windows_totals from public,anon,authenticated;
create function public.observatory() returns jsonb
language sql stable security definer set search_path = '' as $$
  select public.windows_totals() || jsonb_build_object('verified',count(*),'primes',coalesce(sum(expected),0))
  from public.cpu_batches where verified;
$$;
revoke execute on function public.observatory from public;
grant execute on function public.observatory to anon,authenticated;
commit;
