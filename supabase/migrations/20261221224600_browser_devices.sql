begin;

create table public.devices (
  owner_id uuid not null default auth.uid() references public.profiles(id) on delete cascade,
  id uuid not null,
  label text not null check (label = btrim(label) and char_length(label) between 2 and 40 and label !~ '[[:cntrl:]]'),
  created_at timestamptz not null default now(),
  revoked boolean not null default false,
  primary key (owner_id, id)
);

alter table public.devices enable row level security;
revoke all on public.devices from public, anon, authenticated;
grant select, insert (id, label), update (label, revoked) on public.devices to authenticated;

create policy own_devices_read on public.devices for select to authenticated
  using (owner_id = (select auth.uid()));
create policy own_devices_register on public.devices for insert to authenticated
  with check (owner_id = (select auth.uid()) and not revoked);
create policy own_active_devices_edit on public.devices for update to authenticated
  using (owner_id = (select auth.uid()) and not revoked)
  with check (owner_id = (select auth.uid()));

commit;
