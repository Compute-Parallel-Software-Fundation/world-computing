-- Base de test uniquement, avec toutes les migrations.
begin;
do $$
declare
  member uuid := gen_random_uuid();
  device uuid := gen_random_uuid();
  second_device uuid := gen_random_uuid();
begin
  insert into auth.users(id) values(member);
  insert into public.profiles(id,nickname) values(member,'Globe test');
  insert into public.devices(owner_id,id,label) values
    (member,device,'Globe A'), (member,second_device,'Globe B');
  update public.devices set cpu=4,gpu=0,ram=8,vram=0,country='CH'
    where owner_id=member;
  assert not ('CH' = any(public.globe_countries())), 'Existing declarations must remain private';
  assert not (public.observatory()->'countries' ? 'CH'), 'Country counters keep their three-owner threshold';
  update public.devices set globe_visible=true where owner_id=member;
  assert (select count(*)=1 from unnest(public.globe_countries()) c where c='CH'),
    'One consenting owner is enough; duplicate devices must not duplicate countries';
  update public.devices set globe_visible=false where owner_id=member and id=device;
  assert 'CH' = any(public.globe_countries()), 'Another consenting device remains';
  update public.devices set revoked=true where owner_id=member and id=second_device;
  assert not ('CH' = any(public.globe_countries())), 'Revocation removes presence';
  assert not (select globe_visible from public.devices where owner_id=member and id=second_device);
  update public.devices set globe_visible=true where owner_id=member and id=device;
  update public.devices set cpu=null,gpu=null,ram=null,vram=null,country=null where owner_id=member and id=device;
  assert not ('CH' = any(public.globe_countries())), 'Withdrawal removes presence';
  assert not (select globe_visible from public.devices where owner_id=member and id=device);
  update public.devices set cpu=4,gpu=0,ram=8,vram=0,country='CH' where owner_id=member and id=device;
  assert not ('CH' = any(public.globe_countries())), 'Sharing again requires fresh consent';
  perform set_config('request.jwt.claim.sub', member::text, true);
  set local role authenticated;
  update public.devices set globe_visible=true where owner_id=member and id=device;
  assert 'CH' = any(public.globe_countries()), 'Owner can grant consent through RLS';
  update public.devices set country=null where owner_id=member and id=device;
  assert not ('CH' = any(public.globe_countries())), 'Clearing the country removes presence';
  assert not (select globe_visible from public.devices where owner_id=member and id=device);
  reset role;
  set local role anon;
  assert has_function_privilege('anon','public.globe_countries()','execute');
  assert not has_table_privilege('anon','public.devices','select');
end;
$$;
rollback;
