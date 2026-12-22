-- Supabase Cron (pg_cron) must be enabled before scheduling this job.
select cron.schedule(
  'wcn-portal-retention',
  '7 * * * *',
  $$delete from public.portal_events where occurred_at <= now() - interval '30 days'$$
);
