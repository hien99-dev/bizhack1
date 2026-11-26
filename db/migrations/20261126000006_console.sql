-- Console contract (shared with web/): wizard columns on campaign, the web -> pipeline command
-- outbox, workspace settings, the blob store, ledger indexes for the spend screens, route
-- bookkeeping and the console list views (v_campaign_summary, v_lead_list, v_org_list).
-- Plain PostgreSQL 16+ (any host); the Supabase grants at the end run only when the Supabase roles
-- exist. Applied by `bizhack db migrate` (bizhack.db.migrate) in one transaction.

set local search_path = public, extensions;

-- ---------------------------------------------------------------------------------------------
-- campaign: people per org, "duplicate campaign", discovery areas and cap
-- ---------------------------------------------------------------------------------------------

alter table campaign
  add column max_people_per_org smallint not null default 2
    constraint campaign_max_people_per_org_check check (max_people_per_org between 1 and 3),
  add column duplicated_from uuid references campaign (id) on delete set null,
  add column areas text[] not null default '{}',
  add column max_places integer constraint campaign_max_places_check check (max_places > 0);
create index campaign_duplicated_from_idx on campaign (duplicated_from) where duplicated_from is not null;

comment on column campaign.max_people_per_org is 'S9 people target per qualified org: the head plus up to 2 personas (1..3)';
comment on column campaign.duplicated_from is 'Campaign this one was copied from in the console (null = created from scratch)';
comment on column campaign.areas is
  'S1 discovery areas: cities / municipalities as typed in the console, e.g. {Novi Sad,Beograd} ('
  'empty = whole country)';
comment on column campaign.max_places is 'S1 discovery cap: at most this many places per run (null = no cap)';

-- ---------------------------------------------------------------------------------------------
-- command: outbox for web -> pipeline requests. The console inserts a pending row; the AFTER INSERT
-- trigger NOTIFYs channel bizhack_command (delivered on commit) and `bizhack worker commands`
-- claims rows with FOR UPDATE SKIP LOCKED (bizhack.commands). Nothing here sends anything outside.
-- ---------------------------------------------------------------------------------------------

create table command (
  id          uuid primary key default gen_random_uuid(),
  kind        text not null check (kind in (
                'campaign.compile', 'campaign.start', 'campaign.pause', 'campaign.resume', 'campaign.release',
                'campaign.cancel', 'org.rerun_stage')),
  campaign_id uuid references campaign (id) on delete cascade,
  org_id      uuid references org (id) on delete cascade,
  payload     jsonb not null default '{}' check (jsonb_typeof(payload) = 'object'),
  status      text not null default 'pending' check (status in ('pending', 'running', 'done', 'failed')),
  attempts    integer not null default 0 check (attempts >= 0),
  error       text,
  result      jsonb check (result is null or jsonb_typeof(result) = 'object'),
  created_by  text,
  created_at  timestamptz not null default now(),
  started_at  timestamptz,
  finished_at timestamptz,
  constraint command_campaign_required check (campaign_id is not null),
  constraint command_rerun_needs_org check (kind <> 'org.rerun_stage' or org_id is not null)
);
create index command_pending_idx on command (created_at) where status = 'pending';
create index command_status_created_idx on command (status, created_at);
create index command_campaign_idx on command (campaign_id, created_at desc);
create index command_org_idx on command (org_id) where org_id is not null;

comment on table command is
  'Web -> pipeline outbox. Insert with status pending; workers set running/done/failed, attempts, result, error';
comment on column command.payload is
  'Kind-specific arguments, e.g. {"n": 200} for campaign.release, {"stage": "qualify"} for org.rerun_stage';
comment on column command.result is 'Handler output (jsonb object); also records what was not done yet';

create function public.command_notify() returns trigger
language plpgsql
set search_path = ''
as $$
begin
  perform pg_notify('bizhack_command', new.id::text);
  return null;
end;
$$;

create trigger command_notify_after_insert after insert on command
  for each row execute function public.command_notify();

-- ---------------------------------------------------------------------------------------------
-- app_settings: one row (id = true) of workspace defaults for the console
-- ---------------------------------------------------------------------------------------------

create table app_settings (
  id                          boolean primary key default true check (id),
  workspace_name              text not null default 'BizHack' check (btrim(workspace_name) <> ''),
  monthly_budget_usd          numeric(12, 2) not null default 400 check (monthly_budget_usd >= 0),
  default_campaign_budget_usd numeric(12, 2) not null default 50 check (default_campaign_budget_usd >= 0),
  budget_alert_threshold      numeric(4, 3) not null default 0.8 check (budget_alert_threshold between 0 and 1),
  default_country             text not null default 'RS' check (default_country ~ '^[A-Z]{2}$'),
  default_recency_months      integer not null default 12 check (default_recency_months between 1 and 60),
  default_linkedin_mode       text not null default 'xray' check (default_linkedin_mode in ('xray', 'apify', 'off')),
  qa_sample_rate              numeric(4, 3) not null default 0.05 check (qa_sample_rate between 0 and 1),
  qa_min_precision            numeric(4, 3) not null default 0.9 check (qa_min_precision between 0 and 1),
  updated_at                  timestamptz not null default now()
);
create trigger app_settings_set_updated_at before update on app_settings
  for each row execute function public.set_updated_at();

-- PLAN.md cost model: about $400/month all-in at 50k orgs scanned; S11 QA samples 5% and pauses
-- below 0.9 precision.
insert into app_settings (id) values (true) on conflict (id) do nothing;

comment on column app_settings.budget_alert_threshold is 'Alert when a campaign has spent this share of budget_usd (0..1)';
comment on column app_settings.qa_sample_rate is 'S11 QA sampler share of leads (0..1)';
comment on column app_settings.qa_min_precision is 'S11 pauses a campaign when sampled precision drops below this (0..1)';

-- ---------------------------------------------------------------------------------------------
-- blob: default BlobStore backend (bizhack.storage.PostgresBlobStore). content is gzip; size_bytes
-- and sha256 describe the uncompressed bytes. Filesystem / S3 backends keep the same keys.
-- ---------------------------------------------------------------------------------------------

create table blob (
  key          text primary key check (btrim(key) <> '' and length(key) <= 512),
  content      bytea not null,
  content_type text not null default 'application/octet-stream',
  size_bytes   bigint not null check (size_bytes >= 0),
  sha256       text not null check (sha256 ~ '^[0-9a-f]{64}$'),
  created_at   timestamptz not null default now(),
  expires_at   timestamptz
);
create index blob_expires_idx on blob (expires_at) where expires_at is not null;
comment on table blob is 'BlobStore objects (page text, social payloads); content = gzip(bytes)';

comment on column page.storage_key is 'BlobStore key of the extracted text (bizhack.storage; default backend: table blob)';
comment on column social_profile.payload_key is 'BlobStore key of the raw profile payload (bizhack.storage)';

-- ---------------------------------------------------------------------------------------------
-- provider_call: indexes for the spend screens (latest first, per campaign and overall). They
-- replace the ascending ones from the init migration.
-- ---------------------------------------------------------------------------------------------

drop index provider_call_ts_idx;
drop index provider_call_campaign_idx;
create index provider_call_campaign_ts_idx on provider_call (campaign_id, ts desc);
create index provider_call_ts_desc_idx on provider_call (ts desc);

-- ---------------------------------------------------------------------------------------------
-- Routes: several ranked entries may share one adapter (apify_actor runs kaix, alfalfa, compass...),
-- so the natural key uses route_key = adapter[:model|actor_id] (= gateway RouteEntry.key).
-- note: why a row is disabled or what it is for (shown in the console, seeded from routes.yaml by
-- `bizhack db seed-routes`).
-- ---------------------------------------------------------------------------------------------

alter table provider_route
  add column route_key text generated always as (
    adapter || coalesce(':' || coalesce(nullif(params ->> 'model', ''), nullif(params ->> 'actor_id', '')), '')
  ) stored,
  add column note text,
  drop constraint provider_route_natural_key,
  add constraint provider_route_natural_key unique nulls not distinct (capability, purpose, country, route_key);

alter table model_route add column note text;

-- ---------------------------------------------------------------------------------------------
-- source_record.kind: discovery source class, shown as v_org_list.source_kinds
-- ---------------------------------------------------------------------------------------------

alter table source_record
  add column kind text constraint source_record_kind_check
    check (kind in ('registry', 'maps', 'open_data', 'portal', 'web', 'social', 'manual'));
comment on column source_record.kind is
  'registry (gov registers) | maps (Google-derived: kaix, DataForSEO) | open_data (Overture, OSM, '
  'Wikidata) | portal (ticket / venue portals) | web (crawled site) | social | manual';

-- ---------------------------------------------------------------------------------------------
-- Console views (security_invoker: the caller's grants and RLS on the base tables apply).
-- ---------------------------------------------------------------------------------------------

-- One row per campaign: every campaign column plus the headline numbers of lists and headers.
-- leads_counted counts lead.counted (S11 sets it for leads that count toward lead_target, one per
-- org when lead_unit = 'org'); spend = sum(coalesce(actual_usd, est_usd)) of the ledger.
create view v_campaign_summary with (security_invoker = true) as
select
  c.id,
  c.name,
  c.country,
  c.icp_keys,
  c.condition_text,
  c.condition_key,
  c.personas,
  c.persona_pack_id,
  c.lead_target,
  c.lead_unit,
  c.min_contact_tier,
  c.budget_usd,
  c.max_cpl_usd,
  c.daily_org_cap,
  c.recency_months,
  c.linkedin_mode,
  c.levers,
  c.max_people_per_org,
  c.areas,
  c.max_places,
  c.duplicated_from,
  c.deadline,
  c.status,
  c.current_spec_version,
  c.created_by,
  c.approved_by,
  c.approved_at,
  c.created_at,
  c.updated_at,
  coalesce(co.orgs_total, 0)        as orgs_total,
  coalesce(co.orgs_candidate, 0)    as orgs_candidate,
  coalesce(co.orgs_released, 0)     as orgs_released,
  coalesce(co.orgs_in_flight, 0)    as orgs_in_flight,
  coalesce(co.orgs_qualified, 0)    as orgs_qualified,
  coalesce(co.orgs_rejected, 0)     as orgs_rejected,
  coalesce(co.orgs_uncertain, 0)    as orgs_uncertain,
  coalesce(co.orgs_failed, 0)       as orgs_failed,
  coalesce(co.orgs_lead_ready, 0)   as orgs_lead_ready,
  coalesce(l.leads_total, 0)        as leads_total,
  coalesce(l.leads_ready, 0)        as leads_ready,
  coalesce(l.leads_counted, 0)      as leads_counted,
  coalesce(l.leads_freemail, 0)     as leads_freemail,
  jsonb_build_object(
    'A1', coalesce(l.n_a1, 0), 'A2', coalesce(l.n_a2, 0), 'B1', coalesce(l.n_b1, 0),
    'B2', coalesce(l.n_b2, 0), 'C', coalesce(l.n_c, 0), 'D', coalesce(l.n_d, 0)
  )                                 as leads_by_tier,
  coalesce(pc.spend_usd, 0)         as spend_usd,
  coalesce(pc.calls_total, 0)       as calls_total,
  case when coalesce(l.leads_counted, 0) > 0
       then round(coalesce(pc.spend_usd, 0) / l.leads_counted, 4) end   as cost_per_lead_usd,
  coalesce(l.leads_counted, 0)::double precision / c.lead_target       as progress,
  case when c.budget_usd > 0
       then (coalesce(pc.spend_usd, 0) / c.budget_usd)::double precision
       else case when coalesce(pc.spend_usd, 0) > 0 then 1 else 0 end end as budget_used,
  greatest(c.budget_usd - coalesce(pc.spend_usd, 0), 0)                as budget_remaining_usd,
  coalesce(cmd.commands_pending, 0) as commands_pending,
  cmd.last_command_kind,
  cmd.last_command_status,
  pc.last_call_at,
  greatest(c.updated_at, co.last_change_at, pc.last_call_at, l.last_lead_at, cmd.last_command_at)
                                    as last_activity_at
from campaign c
left join lateral (
  select
    count(*)::integer as orgs_total,
    (count(*) filter (where x.status = 'candidate'))::integer as orgs_candidate,
    (count(*) filter (where x.status <> 'candidate'))::integer as orgs_released,
    (count(*) filter (where x.status in ('released', 'fetching', 'fetched', 'prefiltered', 'qualifying',
                                         'social_pending', 'people_pending', 'email_pending')))::integer
      as orgs_in_flight,
    (count(*) filter (where x.status in ('qualified', 'people_pending', 'email_pending', 'lead_ready',
                                         'no_contact')))::integer as orgs_qualified,
    (count(*) filter (where x.status = 'rejected'))::integer as orgs_rejected,
    (count(*) filter (where x.status in ('uncertain', 'parked')))::integer as orgs_uncertain,
    (count(*) filter (where x.status = 'failed'))::integer as orgs_failed,
    (count(*) filter (where x.status = 'lead_ready'))::integer as orgs_lead_ready,
    max(x.updated_at) as last_change_at
  from campaign_org x
  where x.campaign_id = c.id
) co on true
left join lateral (
  select
    count(*)::integer as leads_total,
    (count(*) filter (where x.status = 'ready'))::integer as leads_ready,
    (count(*) filter (where x.counted))::integer as leads_counted,
    (count(*) filter (where cp.email_class in ('org_freemail', 'personal_freemail')))::integer as leads_freemail,
    (count(*) filter (where x.tier = 'A1'))::integer as n_a1,
    (count(*) filter (where x.tier = 'A2'))::integer as n_a2,
    (count(*) filter (where x.tier = 'B1'))::integer as n_b1,
    (count(*) filter (where x.tier = 'B2'))::integer as n_b2,
    (count(*) filter (where x.tier = 'C'))::integer as n_c,
    (count(*) filter (where x.tier = 'D'))::integer as n_d,
    max(x.updated_at) as last_lead_at
  from lead x
  left join contact_point cp on cp.id = x.best_contact_id
  where x.campaign_id = c.id and x.status <> 'suppressed'
) l on true
left join lateral (
  select
    sum(coalesce(x.actual_usd, x.est_usd)) as spend_usd,
    count(*)::integer as calls_total,
    max(x.ts) as last_call_at
  from provider_call x
  where x.campaign_id = c.id
) pc on true
left join lateral (
  select
    (count(*) filter (where x.status in ('pending', 'running')))::integer as commands_pending,
    (array_agg(x.kind order by x.created_at desc))[1] as last_command_kind,
    (array_agg(x.status order by x.created_at desc))[1] as last_command_status,
    max(coalesce(x.finished_at, x.started_at, x.created_at)) as last_command_at
  from command x
  where x.campaign_id = c.id
) cmd on true;

-- One row per lead (suppressed ones included; filter on lead_status): v_lead_export's columns plus
-- what the console's lead list needs (campaign name, evidence count, best phone and email, ICP types).
create view v_lead_list with (security_invoker = true) as
select
  l.id              as lead_id,
  l.campaign_id,
  c.name            as campaign_name,
  l.org_id,
  l.person_id,
  l.best_contact_id,
  l.tier,
  l.persona_key,
  l.score,
  l.counted,
  l.count_reason,
  l.qa_status,
  l.qa_reason,
  l.status          as lead_status,
  l.exported_at,
  l.created_at,
  l.updated_at,
  o.name_orig       as org_name,
  o.name_latn       as org_name_latn,
  o.script          as org_script,
  o.country,
  o.icp_class,
  o.icp_types,
  o.municipality,
  o.city,
  o.website_url,
  o.website_domain,
  p.full_name       as person_name,
  p.name_latn       as person_name_latn,
  p.role_raw        as person_role_raw,
  p.role_norm       as person_role,
  p.role_tier       as person_role_tier,
  p.linkedin_url    as person_linkedin_url,
  p.source_url      as person_source_url,
  p.last_confirmed  as person_last_confirmed,
  cp.channel        as contact_channel,
  cp.value          as contact_value,
  cp.email_class,
  coalesce(cp.email_class in ('org_freemail', 'personal_freemail'), false) as is_freemail,
  cp.verify_status  as contact_verify_status,
  cp.provenance     as contact_provenance,
  cp.source_url     as contact_source_url,
  coalesce(case when cp.channel = 'email' then cp.value end, em.value) as email,
  coalesce(ph.value_norm, o.phones_e164[1], oph.value_norm)          as phone,
  v.id              as verdict_id,
  v.verdict,
  v.evidence_tier,
  v.confidence,
  v.last_event_date,
  coalesce(evc.n, 0) as evidence_count,
  ev.quote_orig     as evidence_quote,
  ev.quote_en       as evidence_quote_en,
  ev.url            as evidence_url,
  ev.channel        as evidence_channel,
  ev.event_date     as evidence_date,
  ev.verified       as evidence_verified
from lead l
join campaign c on c.id = l.campaign_id
join org o on o.id = l.org_id
left join person p on p.id = l.person_id
left join contact_point cp on cp.id = l.best_contact_id
left join campaign_org co on co.campaign_id = l.campaign_id and co.org_id = l.org_id
left join verdict v on v.id = co.verdict_id
left join lateral (
  select x.value from contact_point x
  where x.org_id = l.org_id and x.channel = 'email' and x.person_id is not distinct from l.person_id
  order by x.tier nulls last, x.observed_at
  limit 1
) em on true
left join lateral (
  select x.value_norm from contact_point x
  where l.person_id is not null and x.org_id = l.org_id and x.person_id = l.person_id and x.channel = 'phone'
  order by x.observed_at
  limit 1
) ph on true
left join lateral (
  select x.value_norm from contact_point x
  where x.org_id = l.org_id and x.person_id is null and x.channel = 'phone'
  order by x.observed_at
  limit 1
) oph on true
left join lateral (
  select count(*)::integer as n from evidence e where e.verdict_id = v.id
) evc on true
left join lateral (
  select e.quote_orig, e.quote_en, e.url, e.channel, e.event_date, e.verified
  from evidence e
  where e.verdict_id = v.id
  order by e.verified desc, e.rank, e.event_date desc nulls last, e.created_at
  limit 1
) ev on true;

-- One row per (org, campaign membership); orgs in no campaign get one row with campaign_id null.
-- Org explorer: `where is_latest_membership` (one row per org, most recently updated membership);
-- a campaign's org tab: `where campaign_id = $1`.
create view v_org_list with (security_invoker = true) as
select
  o.id              as org_id,
  o.name_orig,
  o.name_latn,
  o.script,
  o.country,
  o.org_kind,
  o.parent_org_id,
  o.icp_class,
  o.icp_types,
  o.legal_form,
  o.municipality,
  o.city,
  o.address,
  ST_Y(o.geom::geometry) as lat,
  ST_X(o.geom::geometry) as lng,
  o.website_url,
  o.website_domain,
  o.site_key,
  o.has_own_domain,
  o.phones_e164,
  o.status          as lifecycle,
  o.first_seen,
  o.refreshed_at,
  m.id              as campaign_org_id,
  m.campaign_id,
  cm.name           as campaign_name,
  m.status,
  m.p_qual,
  m.p_contact,
  m.est_cost_usd,
  m.priority,
  m.wave_no,
  m.prefilter_band,
  m.verdict_id,
  v.verdict,
  v.confidence,
  v.evidence_tier,
  v.last_event_date,
  m.cost_usd,
  m.attempts,
  m.last_error_class,
  m.released_at,
  m.created_at      as membership_created_at,
  m.updated_at      as membership_updated_at,
  coalesce(m.is_latest, true) as is_latest_membership,
  coalesce(evc.n, 0) as evidence_count,
  lv.verdict        as latest_verdict,
  lv.created_at     as latest_verdict_at,
  coalesce(nc.n, 0) as n_campaigns,
  coalesce(ld.n_leads, 0) as n_leads,
  ld.best_tier,
  coalesce(soc.socials, '[]'::jsonb)     as socials,
  coalesce(ids.identifiers, '[]'::jsonb) as identifiers,
  coalesce(src.source_kinds, '{}')       as source_kinds,
  coalesce(src.source_adapters, '{}')    as source_adapters,
  coalesce(pp.n, 0) as n_persons,
  greatest(o.updated_at, m.updated_at)   as updated_at
from org o
left join lateral (
  select x.*, row_number() over (order by x.updated_at desc, x.id) = 1 as is_latest
  from campaign_org x
  where x.org_id = o.id
) m on true
left join campaign cm on cm.id = m.campaign_id
left join verdict v on v.id = m.verdict_id
left join lateral (
  select count(*)::integer as n from evidence e where e.verdict_id = m.verdict_id
) evc on true
left join lateral (
  select x.verdict, x.created_at from verdict x where x.org_id = o.id
  order by x.created_at desc, x.id
  limit 1
) lv on true
left join lateral (
  select count(*)::integer as n from campaign_org x where x.org_id = o.id
) nc on true
left join lateral (
  select count(*)::integer as n_leads, min(x.tier) as best_tier   -- A1 < A2 < B1 < B2 < C < D
  from lead x
  where x.org_id = o.id and x.status <> 'suppressed' and (m.campaign_id is null or x.campaign_id = m.campaign_id)
) ld on true
left join lateral (
  select jsonb_agg(jsonb_build_object('platform', s.platform, 'handle', s.handle, 'url', s.url)
                   order by s.platform, s.handle) as socials
  from social_profile s
  where s.org_id = o.id
) soc on true
left join lateral (
  select jsonb_agg(jsonb_build_object('scheme', i.scheme, 'value', i.value) order by i.scheme, i.value)
           as identifiers
  from org_identifier i
  where i.org_id = o.id
) ids on true
left join lateral (
  select array_agg(distinct sr.kind) filter (where sr.kind is not null) as source_kinds,
         array_agg(distinct sr.adapter) as source_adapters
  from source_record sr
  where sr.org_id = o.id
) src on true
left join lateral (
  select count(*)::integer as n from person x where x.org_id = o.id
) pp on true;

-- ---------------------------------------------------------------------------------------------
-- RLS (owners bypass it; any other role sees only what a policy grants it)
-- ---------------------------------------------------------------------------------------------

alter table command enable row level security;
alter table app_settings enable row level security;
alter table blob enable row level security;

-- Supabase overlay: the console role "authenticated" reads the console tables and views, queues
-- commands and edits the settings row; blobs stay service-only; "anon" gets nothing.
do $supabase$
begin
  if (select count(*) from pg_roles where rolname in ('anon', 'authenticated', 'service_role')) < 3 then
    raise notice 'Supabase roles not present: skipping the Supabase grants and policies';
    return;
  end if;
  revoke all on command, app_settings, blob, v_campaign_summary, v_lead_list, v_org_list
    from anon, authenticated;
  grant all on command, app_settings, blob to service_role;
  grant select, insert on command to authenticated;
  grant select, update on app_settings to authenticated;
  grant select on v_campaign_summary, v_lead_list, v_org_list to authenticated, service_role;
  -- Base tables behind v_org_list (security_invoker) that the init overlay did not expose.
  grant select on social_profile, org_identifier to authenticated;
  grant select (org_id, kind, adapter) on source_record to authenticated;

  create policy command_read on command for select to authenticated using (true);
  create policy command_insert_pending on command for insert to authenticated
    with check (status = 'pending' and attempts = 0);
  create policy app_settings_read on app_settings for select to authenticated using (true);
  create policy app_settings_update on app_settings for update to authenticated using (true) with check (true);
  create policy social_profile_read on social_profile for select to authenticated using (true);
  create policy org_identifier_read on org_identifier for select to authenticated using (true);
  create policy source_record_read on source_record for select to authenticated using (true);
end;
$supabase$;
