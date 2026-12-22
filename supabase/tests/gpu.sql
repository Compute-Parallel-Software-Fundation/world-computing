-- Base de test locale neuve uniquement, avec les migrations jusqu'à 2.5.0.
begin;
do $$
declare
  member uuid := gen_random_uuid();
  key_a text := repeat('a',64);
  key_b text := repeat('b',64);
  lease_a uuid;
  lease_b uuid;
  reply text;
  payload text;
  snapshot jsonb;
begin
  insert into auth.users(id) values(member);
  insert into public.profiles(id,nickname) values(member,'GPU test');
  insert into public.devices(owner_id,id,label,windows) values
    (member,gen_random_uuid(),'Test A',true),(member,gen_random_uuid(),'Test B',true);
  insert into public.windows_keys(digest,owner_id,device_id)
    select sha256(convert_to(case label when 'Test A' then key_a else key_b end,'UTF8')),member,id
    from public.devices where owner_id=member;
  set local role anon;
  assert not has_table_privilege('anon','public.gpu_batches','select');
  assert public.gpu_job(key_a,'consent_one')='denied';
  assert public.windows_report(key_a,null,8,1,32,16);
  assert public.windows_report(key_b,null,8,1,32,16);
  lease_a := split_part(public.gpu_job(key_a,'consent_one'),':',2)::uuid;
  assert public.gpu_job(key_a,'consent_one')='busy';
  reply := public.gpu_job(key_b,'consent_one');
  assert left(reply,2)='1:';
  lease_b := split_part(reply,':',2)::uuid;
  assert public.gpu_job(key_b,'cancel',lease_a)='denied';
  assert public.gpu_job(key_b,'cancel',lease_b)='cancelled';
  assert public.gpu_job(key_a,'submit',lease_a,repeat('A',349528),100)='denied';
  assert public.observatory()->>'gpu_verified'='0';
  assert public.observatory()->>'gpu_us' is null;
  for batch_index in 0..3 loop
    select replace(encode(string_agg(float4send((512*(1+r%7)*(1+c%5))::real),
      ''::bytea order by r,c),'base64'),E'\n','') into payload
      from generate_series(batch_index*128,batch_index*128+127) r cross join generate_series(0,511) c;
    reply := public.gpu_job(key_a,'consent_one');
    assert left(reply,2)=batch_index::text||':';
    lease_a := split_part(reply,':',2)::uuid;
    if batch_index=0 then
      assert public.gpu_job(key_a,'submit',lease_a,payload,0)='denied';
      lease_a := split_part(public.gpu_job(key_a,'consent_one'),':',2)::uuid;
    end if;
    assert public.gpu_job(key_a,'submit',lease_a,payload,100)='verified';
    assert public.gpu_job(key_a,'submit',lease_a,payload,100)='denied';
  end loop;
  assert public.gpu_job(key_b,'consent_one')='empty';
  snapshot := public.observatory();
  assert snapshot->>'gpu_verified'='4' and snapshot->>'gpu_us'='400';
  assert snapshot->>'verified'='0' and snapshot->>'primes'='0';
end;
$$;
rollback;
