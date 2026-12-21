begin;

create table public.profiles (
  id uuid primary key default auth.uid() references auth.users(id) on delete cascade,
  nickname text not null check (nickname = btrim(nickname) and char_length(nickname) between 2 and 40 and nickname !~ '[[:cntrl:]]'),
  role text not null default 'member' check (role in ('member', 'contributor', 'moderator', 'admin')),
  created_at timestamptz not null default now()
);

alter table public.profiles enable row level security;
revoke all on public.profiles from public, anon, authenticated;
grant select, insert (nickname), update (nickname) on public.profiles to authenticated;

create policy own_profile_read on public.profiles for select to authenticated
  using (id = (select auth.uid()));
create policy own_profile_create on public.profiles for insert to authenticated
  with check (id = (select auth.uid()) and role = 'member');
create policy own_profile_edit on public.profiles for update to authenticated
  using (id = (select auth.uid())) with check (id = (select auth.uid()));

commit;
