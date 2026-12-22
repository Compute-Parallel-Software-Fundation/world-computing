begin;
create table public.gpu_batches (
  batch integer primary key check (batch between 0 and 3),
  expected bytea not null,
  holder bytea references public.windows_keys(digest) on delete set null,
  ticket uuid unique,
  deadline timestamptz,
  kernel_us integer check (kernel_us between 1 and 10000000)
);
alter table public.gpu_batches enable row level security;
revoke all on public.gpu_batches from public,anon,authenticated;

-- Empreinte du bloc complet en ordre ligne, FP32 réseau, base64 sans retours ligne.
insert into public.gpu_batches(batch,expected)
select b, sha256(convert_to(replace(encode(string_agg(
  float4send((512*(1+(128*b+i/512)%7)*(1+(i%512)%5))::real),
  ''::bytea order by i), 'base64'), E'\n', ''), 'UTF8'))
from generate_series(0,3) b cross join generate_series(0,65535) i group by b;

create function public.gpu_job(token text, action text, lease uuid default null,
  matrix text default null, kernel_us integer default null)
returns text language plpgsql security definer set search_path = '' as $$
declare
  key_hash bytea;
  job public.gpu_batches;
begin
  if token is null or token !~ '^[0-9a-f]{64}$' then return 'denied'; end if;
  select k.digest into key_hash from public.windows_keys k
    join public.devices d on d.owner_id=k.owner_id and d.id=k.device_id
    where k.digest=sha256(convert_to(token,'UTF8')) and k.expires is null
      and d.windows and not d.revoked and d.shared_at is not null and d.gpu>0
      and d.last_seen > clock_timestamp()-interval '12 minutes' for update of k,d;
  if not found then return 'denied'; end if;
  if action='consent_one' then
    if exists (select from public.gpu_batches where holder=key_hash and deadline>clock_timestamp()) then return 'busy'; end if;
    select * into job from public.gpu_batches g where g.kernel_us is null
      and (deadline is null or deadline<=clock_timestamp()) order by batch limit 1 for update skip locked;
    if not found then return 'empty'; end if;
    update public.gpu_batches set holder=key_hash, ticket=gen_random_uuid(), deadline=clock_timestamp()+interval '60 seconds'
      where batch=job.batch returning * into job;
    return job.batch::text || ':' || job.ticket::text;
  end if;
  select * into job from public.gpu_batches g where ticket=lease and holder=key_hash
    and g.kernel_us is null for update;
  if not found or job.deadline<=clock_timestamp() then return 'denied'; end if;
  if action='submit' and kernel_us between 1 and 10000000 and octet_length(matrix)=349528 then
    if sha256(convert_to(matrix,'UTF8'))=job.expected then
      update public.gpu_batches set kernel_us=gpu_job.kernel_us,holder=null,ticket=null,deadline=null where batch=job.batch;
      return 'verified';
    end if;
  end if;
  if action in ('cancel','submit') then
    update public.gpu_batches set holder=null,ticket=null,deadline=null where batch=job.batch;
    if action='cancel' then return 'cancelled'; end if;
  end if;
  return 'denied';
end;
$$;
revoke execute on function public.gpu_job from public;
grant execute on function public.gpu_job to anon,authenticated;

alter function public.observatory() rename to cpu_totals;
revoke execute on function public.cpu_totals from public,anon,authenticated;
create function public.observatory() returns jsonb
language sql stable security definer set search_path = '' as $$
  select public.cpu_totals() || jsonb_build_object('gpu_verified',count(kernel_us),'gpu_us',sum(kernel_us))
  from public.gpu_batches;
$$;
revoke execute on function public.observatory from public;
grant execute on function public.observatory to anon,authenticated;
commit;
