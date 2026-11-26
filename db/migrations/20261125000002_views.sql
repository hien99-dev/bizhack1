-- Console views. security_invoker = true (PostgreSQL 15+) so the caller's grants and RLS on the base
-- tables apply; the table owner sees everything.

create view v_campaign_funnel with (security_invoker = true) as
select
  co.campaign_id,
  co.status,
  count(*)::integer  as n_orgs,
  sum(co.cost_usd)   as cost_usd,
  max(co.updated_at) as last_change_at
from campaign_org co
group by co.campaign_id, co.status;

create view v_campaign_spend with (security_invoker = true) as
select
  pc.campaign_id,
  pc.provider,
  pc.stage,
  count(*)::integer                                    as n_calls,
  (count(*) filter (where pc.cache_hit))::integer      as n_cache_hits,
  (count(*) filter (where pc.status = 'error'))::integer as n_errors,
  coalesce(sum(pc.est_usd), 0)                         as est_usd,
  sum(pc.actual_usd)                                   as actual_usd,
  coalesce(sum(coalesce(pc.actual_usd, pc.est_usd)), 0) as spend_usd,
  min(pc.ts)                                           as first_call_at,
  max(pc.ts)                                           as last_call_at
from provider_call pc
where pc.campaign_id is not null
group by pc.campaign_id, pc.provider, pc.stage;

-- One row per non-suppressed lead, with its best contact and strongest evidence quote.
create view v_lead_export with (security_invoker = true) as
select
  l.id              as lead_id,
  l.campaign_id,
  l.org_id,
  l.person_id,
  l.tier,
  l.persona_key,
  l.score,
  l.counted,
  l.qa_status,
  l.status          as lead_status,
  l.exported_at,
  l.created_at,
  o.name_orig       as org_name,
  o.name_latn       as org_name_latn,
  o.country,
  o.icp_class,
  o.municipality,
  o.city,
  o.website_url,
  o.website_domain,
  p.full_name       as person_name,
  p.role_raw        as person_role_raw,
  p.role_norm       as person_role,
  p.role_tier       as person_role_tier,
  p.linkedin_url    as person_linkedin_url,
  p.source_url      as person_source_url,
  p.last_confirmed  as person_last_confirmed,
  cp.channel        as contact_channel,
  cp.value          as contact_value,
  cp.email_class,
  cp.verify_status  as contact_verify_status,
  cp.provenance     as contact_provenance,
  cp.source_url     as contact_source_url,
  v.id              as verdict_id,
  v.verdict,
  v.evidence_tier,
  v.confidence,
  v.last_event_date,
  ev.quote_orig     as evidence_quote,
  ev.quote_en       as evidence_quote_en,
  ev.url            as evidence_url,
  ev.event_date     as evidence_date,
  ev.verified       as evidence_verified
from lead l
join org o on o.id = l.org_id
left join person p on p.id = l.person_id
left join contact_point cp on cp.id = l.best_contact_id
left join campaign_org co on co.campaign_id = l.campaign_id and co.org_id = l.org_id
left join verdict v on v.id = co.verdict_id
left join lateral (
  select e.quote_orig, e.quote_en, e.url, e.event_date, e.verified
  from evidence e
  where e.verdict_id = v.id
  order by e.verified desc, e.rank, e.event_date desc nulls last, e.created_at
  limit 1
) ev on true
where l.status <> 'suppressed';

-- Supabase overlay: only when the Supabase roles exist.
do $supabase$
begin
  if (select count(*) from pg_roles where rolname in ('anon', 'authenticated', 'service_role')) < 3 then
    return;
  end if;
  revoke all on v_campaign_funnel, v_campaign_spend, v_lead_export from anon, authenticated;
  grant select on v_campaign_funnel, v_campaign_spend, v_lead_export to authenticated, service_role;
end;
$supabase$;
