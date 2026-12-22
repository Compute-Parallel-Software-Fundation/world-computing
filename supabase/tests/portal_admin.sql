-- Disposable PostgreSQL only. Requires auth.uid() reading request.jwt.claim.sub.
begin;
do $$
declare
  administrator uuid := gen_random_uuid();
  member uuid := gen_random_uuid();
  browser uuid := gen_random_uuid();
  pc uuid;
  snapshot jsonb;
begin
  insert into auth.users(id,email) values(administrator,'admin@example.invalid'),(member,'user@example.invalid');
  insert into public.profiles(id,nickname,role) values(administrator,'Admin','admin'),(member,'Member','member');
  update auth.users set last_sign_in_at=now() where id=member;
  update auth.users set last_sign_in_at=last_sign_in_at where id=member;
  insert into public.portal_events(occurred_at,actor,target,action)
    values(now()-interval '31 days',member,member,'login');
  assert not has_function_privilege('anon','public.portal_admin_overview(integer,integer,text)','execute');
  assert not has_function_privilege('anon','public.portal_admin_action(text,uuid,uuid)','execute');
  assert not has_table_privilege('authenticated','public.portal_events','select');
  set local role authenticated;
  perform set_config('request.jwt.claim.sub',member::text,true);
  insert into public.devices(id,label) values(browser,'Browser');
  pc := public.register_windows('Windows',encode(sha256(convert_to(repeat('a',64),'UTF8')),'hex'));
  assert public.windows_report(repeat('a',64),repeat('b',64),8,1,32,16);
  begin
    perform public.portal_admin_overview(0,0,'');
    raise exception 'member read admin data';
  exception when insufficient_privilege then null; end;
  begin
    perform public.portal_admin_action('suspend',member);
    raise exception 'member performed admin action';
  exception when insufficient_privilege then null; end;
  perform set_config('request.jwt.claim.sub',administrator::text,true);
  snapshot := public.portal_admin_overview(0,0,'USER@');
  assert jsonb_array_length(snapshot->'accounts')=1;
  assert jsonb_array_length(snapshot#>'{accounts,0,devices}')=2;
  assert jsonb_array_length(snapshot->'events')=1;
  assert snapshot#>>'{events,0,action}'='login';
  begin
    perform public.portal_admin_action('suspend',administrator);
    raise exception 'self-suspension accepted' using errcode='XX000';
  exception when raise_exception then null; end;
  perform public.portal_admin_action('revoke',member,browser);
  perform public.portal_admin_action('suspend',member);
  perform set_config('request.jwt.claim.sub',member::text,true);
  assert public.portal_suspended();
  assert not exists(select from public.profiles);
  assert not exists(select from public.devices);
  assert not public.windows_report(repeat('b',64),null,8,1,32,16);
  assert public.gpu_job(repeat('b',64),'consent_one')='denied';
  begin
    perform public.register_windows('Forbidden',repeat('c',64));
    raise exception 'suspended Windows association';
  exception when insufficient_privilege then null; end;
  begin
    insert into public.devices(id,label) values(gen_random_uuid(),'Forbidden');
    raise exception 'suspended browser association';
  exception when insufficient_privilege then null; end;
  perform set_config('request.jwt.claim.sub',administrator::text,true);
  perform public.portal_admin_action('restore',member);
  snapshot := public.portal_admin_overview(0,0,'');
  assert jsonb_array_length(snapshot->'events')=4;
  assert snapshot#>>'{events,0,action}'='restore';
  perform set_config('request.jwt.claim.sub',member::text,true);
  assert not public.portal_suspended();
  assert (select count(*) from public.devices where revoked)=2;
  assert not public.windows_report(repeat('b',64),null,8,1,32,16);
  insert into public.devices(id,label) values(gen_random_uuid(),'New browser');
end;
$$;
rollback;
