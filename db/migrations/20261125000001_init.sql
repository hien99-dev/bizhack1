-- BizHack core schema (Phase 0).
-- Source: docs/PLAN.md "Key tables" and docs/research/03-architecture-synthesis.txt [data_model].
-- The compliance layer (jurisdiction_policy, lia_record, notice_template, dsar_request, export_audit,
-- registry_person_staging) and per-person policy columns are deliberately omitted: legal work is parked.
-- Conventions: uuid PKs, timestamptz, text + CHECK for enums, natural-key UNIQUE constraints for upserts.

-- Portability: runs on any PostgreSQL 16+ that provides the postgis and pg_trgm extensions (local
-- Docker postgis/postgis:16-3.4, Supabase, other managed Postgres). Role-specific statements are
-- guarded (see the Supabase overlay at the end); nothing here needs a Supabase-only feature.

do $$
declare
  missing text;
begin
  select string_agg(req.name, ', ' order by req.name) into missing
  from unnest(array['pg_trgm', 'postgis']) as req (name)
  where not exists (select from pg_available_extensions a where a.name = req.name);
  if missing is not null then
    raise exception 'BizHack needs the PostgreSQL extension(s) %, which this server does not provide', missing
      using hint = 'Use PostgreSQL 16+ with PostGIS and contrib (pg_trgm), e.g. the postgis/postgis:16-3.4 '
                   'image (docker compose up -d db). On managed Postgres, enable both extensions first.';
  end if;
end;
$$;

-- Extensions go into the "extensions" schema (the Supabase convention); an extension that already
-- exists elsewhere (the postgis image preinstalls PostGIS into public) is left where it is.
create schema if not exists extensions;
set search_path = public, extensions;

create extension if not exists pg_trgm with schema extensions;
create extension if not exists postgis with schema extensions;

-- New sessions must resolve similarity(), gin_trgm_ops and ST_* too: add "extensions" to the
-- database's search_path unless one is already configured. Needs database ownership; otherwise put
-- "extensions" on the connecting role's search_path (Supabase roles already have it).
do $$
begin
  if not exists (
    select from pg_db_role_setting s
    join pg_database d on d.oid = s.setdatabase
    where d.datname = current_database() and s.setrole = 0
      and exists (select from unnest(s.setconfig) c where c like 'search_path=%')
  ) then
    execute format('alter database %I set search_path = "$user", public, extensions', current_database());
  end if;
exception
  when insufficient_privilege then
    raise notice 'not the database owner: add "extensions" to the search_path of the roles that query BizHack';
end;
$$;

create or replace function public.set_updated_at() returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

-- ---------------------------------------------------------------------------------------------
-- Shared org layer
-- ---------------------------------------------------------------------------------------------

create table org (
  id             uuid primary key default gen_random_uuid(),
  country        text not null check (country ~ '^[A-Z]{2}$'),
  org_kind       text not null default 'legal_entity' check (org_kind in ('legal_entity', 'location')),
  parent_org_id  uuid references org (id) on delete set null,
  icp_class      text check (icp_class in ('public', 'ngo_club', 'private')),
  icp_types      text[] not null default '{}',
  name_orig      text not null check (btrim(name_orig) <> ''),
  script         text check (script in ('Cyrl', 'Latn', 'mixed')),   -- = normalise.detect_script(); 'none' -> null
  name_latn      text,
  key_ascii_dj   text,          -- normalise_for_match(name, dj_mode="dj")
  key_ascii_d    text,          -- normalise_for_match(name, dj_mode="d")
  key_digraph    text,
  acronym_keys   text[] not null default '{}',
  legal_form     text,
  nace           text[] not null default '{}',
  municipality   text,
  city           text,
  address        text,
  geom           geography(Point, 4326),
  website_url    text,
  website_domain text,
  site_key       text,          -- registrable domain, or host+path on shared hosts (skole.hr, wixsite...)
  has_own_domain boolean,
  phones_e164    text[] not null default '{}',
  size_proxy     jsonb not null default '{}',
  status         text not null default 'active' check (status in ('active', 'closed', 'parked')),
  prov           jsonb not null default '{}',  -- field -> source_record.id
  first_seen     timestamptz not null default now(),
  refreshed_at   timestamptz,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),
  constraint org_not_own_parent check (parent_org_id <> id)
);
create index org_country_icp_idx on org (country, icp_class);
create index org_parent_idx on org (parent_org_id) where parent_org_id is not null;
create index org_site_key_idx on org (site_key) where site_key is not null;
create index org_website_domain_idx on org (website_domain) where website_domain is not null;
create index org_key_ascii_dj_trgm_idx on org using gin (key_ascii_dj gin_trgm_ops);
create index org_key_ascii_d_trgm_idx on org using gin (key_ascii_d gin_trgm_ops);
create index org_acronym_keys_idx on org using gin (acronym_keys);
create index org_phones_idx on org using gin (phones_e164);
create index org_geom_gist_idx on org using gist (geom);

create table source_record (
  id              uuid primary key default gen_random_uuid(),
  adapter         text not null,
  adapter_version text not null,
  source_key      text not null,
  country         text check (country ~ '^[A-Z]{2}$'),
  licence         text,
  outreach_use    boolean not null default true,   -- false for non-commercial licences
  payload         jsonb not null default '{}',     -- whitelisted fields only
  payload_hash    text not null,
  fetched_at      timestamptz not null default now(),
  org_id          uuid references org (id) on delete set null,
  match_method    text,
  match_score     real,
  created_at      timestamptz not null default now(),
  constraint source_record_natural_key unique (adapter, source_key, payload_hash)
);
create index source_record_org_idx on source_record (org_id);

-- Golden keys: HR_OIB, HR_MBS, RS_MB, RS_PIB, ME_PIB, SI_MS, XK_NUI, AL_NIPT, MK_EMBS, BA_JIB, GMAPS_CID,
-- PLACE_ID, DFS_ID, OVERTURE_GERS, OSM, WIKIDATA, FB_PAGE_ID, IG_USER, ULAZNICE_ORG, DOMAIN ...
create table org_identifier (
  id               uuid primary key default gen_random_uuid(),
  org_id           uuid not null references org (id) on delete cascade,
  scheme           text not null check (scheme ~ '^[A-Z][A-Z0-9_]{1,31}$'),
  value            text not null check (btrim(value) <> ''),
  source_record_id uuid references source_record (id) on delete set null,
  created_at       timestamptz not null default now(),
  constraint org_identifier_scheme_value_key unique (scheme, value)
);
create index org_identifier_org_idx on org_identifier (org_id);

create table org_text (
  id               uuid primary key default gen_random_uuid(),
  org_id           uuid not null references org (id) on delete cascade,
  kind             text not null check (kind in ('registry_goals', 'target_groups', 'ngo_areas', 'activity_desc')),
  text             text not null,
  text_hash        text generated always as (md5(text)) stored,
  source_record_id uuid references source_record (id) on delete set null,
  created_at       timestamptz not null default now(),
  constraint org_text_natural_key unique (org_id, kind, text_hash)
);

-- ---------------------------------------------------------------------------------------------
-- Campaign definitions
-- ---------------------------------------------------------------------------------------------

create table icp (
  id         uuid primary key default gen_random_uuid(),
  key        text not null check (key ~ '^[a-z0-9_]+$'),
  version    integer not null default 1 check (version > 0),
  label      text,
  source_map jsonb not null default '{}',   -- NACE/KD/NKD, DataForSEO categories, OSM/Overture tags, registry selectors
  created_at timestamptz not null default now(),
  constraint icp_key_version_key unique (key, version)
);

create table condition (
  id            uuid primary key default gen_random_uuid(),
  condition_key text not null unique,        -- reuse key for verdicts
  text          text not null,
  version       integer not null default 1 check (version > 0),
  lexicon       jsonb not null default '{}',
  path_lexicon  jsonb not null default '{}',
  rubric        jsonb not null default '{}',
  json_schema   jsonb not null default '{}',
  fewshots      jsonb not null default '[]',
  calibration   jsonb not null default '{}',
  created_at    timestamptz not null default now()
);

create table persona_pack (
  id         uuid primary key default gen_random_uuid(),
  key        text not null,
  country    text not null check (country ~ '^[A-Z]{2}$'),
  version    integer not null default 1 check (version > 0),
  titles     jsonb not null default '{}',   -- localized title -> persona_key, role_tier
  created_at timestamptz not null default now(),
  constraint persona_pack_natural_key unique (key, country, version)
);

create table campaign (
  id                   uuid primary key default gen_random_uuid(),
  name                 text not null check (btrim(name) <> ''),
  country              text not null check (country ~ '^[A-Z]{2}$'),
  icp_keys             text[] not null check (cardinality(icp_keys) > 0),
  condition_text       text not null,
  condition_key        text references condition (condition_key) on update cascade on delete set null,
  personas             jsonb not null default '[]' check (jsonb_typeof(personas) = 'array'),
  persona_pack_id      uuid references persona_pack (id) on delete set null,
  lead_target          integer not null check (lead_target > 0),
  lead_unit            text not null default 'org' check (lead_unit in ('org', 'person')),
  min_contact_tier     text check (min_contact_tier in ('A1', 'A2', 'B1', 'B2', 'C', 'D')),
  budget_usd           numeric(12, 2) not null check (budget_usd >= 0),
  max_cpl_usd          numeric(12, 4) check (max_cpl_usd > 0),
  daily_org_cap        integer check (daily_org_cap > 0),
  recency_months       integer not null default 12 check (recency_months between 1 and 60),
  linkedin_mode        text not null default 'xray' check (linkedin_mode in ('xray', 'apify', 'off')),
  levers               jsonb not null default '{}' check (jsonb_typeof(levers) = 'object'),
  deadline             date,
  status               text not null default 'draft'
                       check (status in ('draft', 'approved', 'running', 'paused', 'budget_blocked', 'exhausted', 'done')),
  current_spec_version integer,
  created_by           uuid,
  approved_by          uuid,
  approved_at          timestamptz,
  created_at           timestamptz not null default now(),
  updated_at           timestamptz not null default now()
);
create index campaign_status_idx on campaign (status);

create table campaign_spec (
  id             uuid primary key default gen_random_uuid(),
  campaign_id    uuid not null references campaign (id) on delete cascade,
  version        integer not null check (version > 0),
  icp_mapping    jsonb not null default '{}',
  lexicon        jsonb not null default '{}',
  rubric         jsonb not null default '{}',
  persona_map    jsonb not null default '{}',
  prior_weights  jsonb not null default '{}',
  signal_queries jsonb not null default '[]',
  feasibility    jsonb not null default '{}',
  compiled_by    text,
  created_at     timestamptz not null default now(),
  approved_at    timestamptz,
  approved_by    uuid,
  constraint campaign_spec_version_key unique (campaign_id, version)
);

-- ---------------------------------------------------------------------------------------------
-- Evals (before model_route, which links the passing eval_run)
-- ---------------------------------------------------------------------------------------------

create table eval_set (
  id            uuid primary key default gen_random_uuid(),
  key           text not null unique,
  purpose       text not null default 'qualify',
  condition_key text references condition (condition_key) on update cascade on delete set null,
  description   text,
  created_at    timestamptz not null default now()
);

create table eval_item (
  id                uuid primary key default gen_random_uuid(),
  eval_set_id       uuid not null references eval_set (id) on delete cascade,
  item_key          text not null,
  kind              text not null default 'org' check (kind in ('org', 'person_page')),
  org_id            uuid references org (id) on delete restrict,   -- gold labels are costly; block silent loss
  condition_key     text references condition (condition_key) on update cascade,
  lang_group        text,           -- e.g. sr-Cyrl, sr-Latn/cnr, hr
  gold              text check (gold in ('yes', 'no', 'uncertain', 'no_signal')),
  gold_payload      jsonb not null default '{}',
  gold_evidence_url text,
  labeller          text,
  split             text not null default 'test' check (split in ('fewshot', 'calibration', 'dev', 'test')),
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now(),
  constraint eval_item_natural_key unique (eval_set_id, item_key)
);

create table eval_run (
  id             uuid primary key default gen_random_uuid(),
  eval_set_id    uuid not null references eval_set (id) on delete cascade,
  purpose        text not null,
  route          jsonb not null default '{}',   -- snapshot of the evaluated route
  prompt_version text,
  metrics        jsonb not null default '{}',
  cost_usd       numeric(12, 6) not null default 0 check (cost_usd >= 0),
  passed         boolean,
  started_at     timestamptz not null default now(),
  finished_at    timestamptz
);
create index eval_run_set_idx on eval_run (eval_set_id, started_at desc);

-- ---------------------------------------------------------------------------------------------
-- Routing (switching provider or model is a data change)
-- ---------------------------------------------------------------------------------------------

create table provider_route (
  id            uuid primary key default gen_random_uuid(),
  capability    text not null,
  purpose       text not null default '*',     -- '*' = any purpose
  country       text check (country ~ '^[A-Z]{2}$'),   -- null = any country
  rank          integer not null default 0 check (rank >= 0),
  provider      text not null,
  adapter       text not null,
  params        jsonb not null default '{}',
  enabled       boolean not null default true,
  circuit_state text not null default 'closed' check (circuit_state in ('closed', 'open', 'half_open')),
  circuit_until timestamptz,
  daily_cap_usd numeric(12, 2) check (daily_cap_usd >= 0),
  residency     text check (residency in ('eu', 'us', 'cn', 'mixed')),
  pii_allowed   boolean not null default false,
  tos_class     text check (tos_class in ('official', 'licensed', 'scraping_grey')),
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now(),
  constraint provider_route_natural_key unique nulls not distinct (capability, purpose, country, adapter)
);
create index provider_route_lookup_idx on provider_route (capability, purpose, rank) where enabled;

create table model_route (
  id                 uuid primary key default gen_random_uuid(),
  purpose            text not null,             -- task name: qualify, qualify_escalate, extract_people ...
  rank               integer not null default 0 check (rank >= 0),
  endpoint           text not null check (endpoint in ('openrouter', 'google_byok', 'vertex_eu', 'mistral_eu')),
  model_id           text not null,
  provider_params    jsonb not null default '{}',
  reasoning          text not null default 'off' check (reasoning in ('off', 'low', 'medium', 'high')),
  max_tokens         integer check (max_tokens > 0),
  price_in_per_mtok  numeric(12, 6) check (price_in_per_mtok >= 0),
  price_out_per_mtok numeric(12, 6) check (price_out_per_mtok >= 0),
  prompt_version     text,
  eval_run_id        uuid references eval_run (id) on delete set null,
  enabled            boolean not null default true,
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now(),
  constraint model_route_natural_key unique (purpose, endpoint, model_id, reasoning)
);
create index model_route_lookup_idx on model_route (purpose, rank) where enabled;

-- ---------------------------------------------------------------------------------------------
-- Crawl and social
-- ---------------------------------------------------------------------------------------------

create table page (
  id            uuid primary key default gen_random_uuid(),
  org_id        uuid references org (id) on delete cascade,
  url_canonical text not null,
  final_url     text,
  kind          text not null default 'other'
                check (kind in ('home', 'events', 'about', 'contact', 'team', 'pdf_plan', 'other')),
  http_status   smallint,
  content_hash  text not null,
  script        text check (script in ('Cyrl', 'Latn', 'mixed')),
  lang          text,
  render_mode   text not null default 'http' check (render_mode in ('http', 'playwright', 'cf_browser', 'jina')),
  text_len      integer check (text_len >= 0),
  storage_key   text,                           -- Supabase Storage object with the extracted text
  lastmod       timestamptz,
  fetched_at    timestamptz not null default now(),
  expires_at    timestamptz,
  created_at    timestamptz not null default now(),
  constraint page_url_content_key unique (url_canonical, content_hash)
);
create index page_org_idx on page (org_id);
create index page_expires_idx on page (expires_at) where expires_at is not null;

create table page_signal (
  page_id           uuid primary key references page (id) on delete cascade,
  jsonld_events     jsonb not null default '[]',
  dates             date[] not null default '{}',
  socials           text[] not null default '{}',
  emails            text[] not null default '{}',
  phones            text[] not null default '{}',
  ids               jsonb not null default '{}',
  people_blocks_ref text,
  extractor_version text,
  extracted_at      timestamptz not null default now()
);

create table event_signal (
  id               uuid primary key default gen_random_uuid(),
  source           text not null,
  url              text not null,
  title            text,
  start_date       date,
  end_date         date,
  venue_name       text,
  venue_org_id     uuid references org (id) on delete set null,
  organizer_name   text,
  organizer_org_id uuid references org (id) on delete set null,
  organizer_kind   text check (organizer_kind in ('icp', 'venue', 'agency')),
  is_kids_family   boolean,
  matched_terms    text[] not null default '{}',
  campaign_id      uuid references campaign (id) on delete set null,
  fetched_at       timestamptz not null default now(),
  created_at       timestamptz not null default now(),
  constraint event_signal_source_url_key unique (source, url)
);
create index event_signal_organizer_idx on event_signal (organizer_org_id) where organizer_org_id is not null;
create index event_signal_venue_idx on event_signal (venue_org_id) where venue_org_id is not null;

create table social_profile (
  id           uuid primary key default gen_random_uuid(),
  org_id       uuid references org (id) on delete set null,
  platform     text not null check (platform in ('facebook', 'instagram', 'linkedin', 'tiktok', 'youtube', 'x')),
  handle       text not null,
  platform_id  text,
  url          text,
  match_method text,
  match_score  real,
  followers    integer,
  last_post_at timestamptz,
  fetched_at   timestamptz,
  payload_key  text,
  expires_at   timestamptz,
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now(),
  constraint social_profile_platform_handle_key unique (platform, handle)
);
create index social_profile_org_idx on social_profile (org_id);

create table social_post (
  id          uuid primary key default gen_random_uuid(),
  profile_id  uuid not null references social_profile (id) on delete cascade,
  url         text not null,
  posted_at   timestamptz,
  text_masked text,
  ocr_masked  text,
  expires_at  timestamptz,
  created_at  timestamptz not null default now(),
  constraint social_post_profile_url_key unique (profile_id, url)
);

-- ---------------------------------------------------------------------------------------------
-- People and contacts
-- ---------------------------------------------------------------------------------------------

create table domain_fact (
  id                   uuid primary key default gen_random_uuid(),
  domain               text not null unique check (domain = lower(domain)),   -- punycode (idna) form
  mx_hosts             text[] not null default '{}',
  mx_provider          text,
  is_freemail          boolean not null default false,
  catch_all            boolean,
  catch_all_checked_at timestamptz,
  email_pattern        text,                  -- e.g. {first}.{last}
  pattern_support_n    integer not null default 0 check (pattern_support_n >= 0),
  last_bounce_at       timestamptz,
  checked_at           timestamptz,
  created_at           timestamptz not null default now(),
  updated_at           timestamptz not null default now()
);

create table person (
  id              uuid primary key default gen_random_uuid(),
  org_id          uuid not null references org (id) on delete cascade,
  campaign_id     uuid references campaign (id) on delete set null,   -- campaign that discovered the person
  full_name       text not null check (btrim(full_name) <> '' and full_name !~ '[0-9]{11}'),
  name_latn       text,
  name_key        text not null,             -- normalise_for_match(full_name)
  name_keys       text[] not null default '{}',
  role_raw        text,
  role_norm       text,
  persona_key     text,
  role_tier       text check (role_tier in ('T1', 'T2', 'T3')),
  source_type     text not null check (source_type in (
                    'registry', 'org_site', 'org_pdf', 'org_social', 'linkedin_xray', 'linkedin_apify', 'vendor', 'manual')),
  source_ref      text,
  source_url      text,
  snapshot_sha256 text,
  linkedin_url    text,
  first_seen      timestamptz not null default now(),
  last_confirmed  timestamptz,
  stale_flag      boolean not null default false,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now(),
  constraint person_org_name_key unique (org_id, name_key)
);
create index person_campaign_idx on person (campaign_id) where campaign_id is not null;

create table contact_point (
  id              uuid primary key default gen_random_uuid(),
  org_id          uuid not null references org (id) on delete cascade,
  person_id       uuid references person (id) on delete cascade,
  channel         text not null check (channel in ('email', 'phone', 'form', 'fb_inbox', 'ig_dm', 'linkedin')),
  value           text not null,
  value_norm      text not null,
  email_class     text check (email_class in ('personal_work', 'role', 'org_freemail', 'personal_freemail')),
  provenance      text not null check (
                    provenance in ('org_published', 'registry', 'org_social', 'pattern')
                    or provenance ~ '^(finder|vendor)(:[a-z0-9_.-]+)?$'),   -- e.g. finder:icypeas
  source_url      text,
  excerpt         text,
  snapshot_sha256 text,
  observed_at     timestamptz not null default now(),
  verify_status   text not null default 'not_checked' check (verify_status in (   -- = email.verify.VerifyStatus
                    'valid', 'invalid', 'catch_all', 'unknown', 'disposable', 'freemail_published', 'not_checked')),
  verifier        text,
  verified_at     timestamptz,
  tier            text check (tier in ('A1', 'A2', 'B1', 'B2', 'C', 'D')),
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now(),
  constraint contact_point_email_class_only_email check (email_class is null or channel = 'email'),
  constraint contact_point_natural_key unique nulls not distinct (org_id, channel, value_norm, person_id)
);
create index contact_point_person_idx on contact_point (person_id) where person_id is not null;
create index contact_point_value_idx on contact_point (channel, value_norm);

-- ---------------------------------------------------------------------------------------------
-- Qualification
-- ---------------------------------------------------------------------------------------------

create table verdict (
  id              uuid primary key default gen_random_uuid(),
  org_id          uuid not null references org (id) on delete cascade,
  condition_key   text not null references condition (condition_key) on update cascade,
  evidence_hash   text not null,
  prompt_version  text not null,
  model_route_id  uuid references model_route (id) on delete set null,
  model_id        text,
  verdict         text not null check (verdict in ('yes', 'no', 'uncertain', 'no_signal')),
  evidence_tier   text check (evidence_tier in ('A', 'B')),
  confidence      real check (confidence between 0 and 1),
  audience        text[] not null default '{}',
  event_types     text[] not null default '{}',
  last_event_date date,
  coverage_months numeric(5, 1) check (coverage_months >= 0),
  rationale       text,
  escalated       boolean not null default false,
  tokens_in       integer check (tokens_in >= 0),
  tokens_out      integer check (tokens_out >= 0),
  cost_usd        numeric(12, 6) not null default 0 check (cost_usd >= 0),
  created_at      timestamptz not null default now(),
  constraint verdict_natural_key unique (org_id, condition_key, evidence_hash, prompt_version)
);

create table evidence (
  id         uuid primary key default gen_random_uuid(),
  verdict_id uuid not null references verdict (id) on delete cascade,
  channel    text not null check (channel in ('web', 'fb', 'ig', 'event', 'registry')),
  url        text not null,
  quote_orig text not null,
  quote_hash text generated always as (md5(quote_orig)) stored,
  quote_en   text,
  event_date date,
  verified   boolean not null default false,  -- deterministic quote check against the source text
  rank       smallint not null default 0,      -- 0 = strongest
  page_id    uuid references page (id) on delete set null,
  created_at timestamptz not null default now(),
  constraint evidence_natural_key unique (verdict_id, url, quote_hash)
);

-- Per-org state machine for a campaign.
create table campaign_org (
  id               uuid primary key default gen_random_uuid(),
  campaign_id      uuid not null references campaign (id) on delete cascade,
  org_id           uuid not null references org (id) on delete cascade,
  status           text not null default 'candidate' check (status in (
                     'candidate', 'released', 'fetching', 'fetched', 'prefiltered', 'qualifying', 'qualified',
                     'rejected', 'uncertain', 'parked', 'social_pending', 'people_pending', 'email_pending',
                     'lead_ready', 'no_contact', 'failed')),
  stratum          text,
  decile           smallint check (decile between 1 and 10),
  p_qual           real check (p_qual between 0 and 1),
  p_contact        real check (p_contact between 0 and 1),
  est_cost_usd     numeric(12, 6) check (est_cost_usd >= 0),
  priority         double precision not null default 0,
  wave_no          integer,
  prefilter_band   text check (prefilter_band in ('strong', 'weak', 'none')),
  verdict_id       uuid references verdict (id) on delete set null,
  recheck_at       timestamptz,
  cost_usd         numeric(12, 6) not null default 0 check (cost_usd >= 0),
  attempts         integer not null default 0 check (attempts >= 0),
  last_error_class text,
  released_at      timestamptz,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  constraint campaign_org_campaign_org_key unique (campaign_id, org_id)
);
create index campaign_org_queue_idx on campaign_org (campaign_id, status, priority desc);
create index campaign_org_org_idx on campaign_org (org_id);
create index campaign_org_stale_idx on campaign_org (status, updated_at);   -- reaper

-- ---------------------------------------------------------------------------------------------
-- Output
-- ---------------------------------------------------------------------------------------------

create table lead (
  id              uuid primary key default gen_random_uuid(),
  campaign_id     uuid not null references campaign (id) on delete cascade,
  org_id          uuid not null references org (id) on delete cascade,
  person_id       uuid references person (id) on delete cascade,   -- null = org-level lead
  best_contact_id uuid references contact_point (id) on delete set null,
  tier            text not null check (tier in ('A1', 'A2', 'B1', 'B2', 'C', 'D')),
  persona_key     text,
  score           real,
  counted         boolean not null default false,
  count_reason    text,
  qa_status       text not null default 'pending' check (qa_status in ('pending', 'pass', 'fail', 'skipped')),
  qa_reason       text,
  status          text not null default 'ready' check (status in (
                    'ready', 'exported', 'in_outreach', 'replied', 'suppressed', 'expired')),
  exported_at     timestamptz,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now(),
  constraint lead_named_tier_needs_person check (tier = 'D' or person_id is not null),
  constraint lead_campaign_org_person_key unique nulls not distinct (campaign_id, org_id, person_id)
);
create index lead_org_idx on lead (org_id);
create index lead_campaign_tier_idx on lead (campaign_id, tier);

create table manual_task (
  id          uuid primary key default gen_random_uuid(),
  kind        text not null check (kind in ('call', 'linkedin', 'form', 'fb_inbox', 'ig_dm', 'research')),
  status      text not null default 'open' check (status in ('open', 'in_progress', 'done', 'skipped')),
  campaign_id uuid references campaign (id) on delete cascade,
  org_id      uuid references org (id) on delete cascade,
  lead_id     uuid references lead (id) on delete cascade,
  person_id   uuid references person (id) on delete cascade,
  payload     jsonb not null default '{}',     -- e.g. X-ray query URLs, call script inputs
  script      text,
  outcome     text,
  assigned_to uuid,
  done_by     uuid,
  done_at     timestamptz,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now(),
  constraint manual_task_has_subject check (campaign_id is not null or org_id is not null or lead_id is not null)
);
create index manual_task_queue_idx on manual_task (status, kind, created_at);
create index manual_task_campaign_idx on manual_task (campaign_id) where campaign_id is not null;
create index manual_task_lead_idx on manual_task (lead_id) where lead_id is not null;

-- Never purged. value_hash = sha256 hex of the normalised value (lower-case email/domain, E.164 phone, org uuid).
create table suppression (
  id         uuid primary key default gen_random_uuid(),
  kind       text not null check (kind in ('email', 'domain', 'phone', 'org')),
  value_hash text not null check (value_hash ~ '^[0-9a-f]{64}$'),
  reason     text,
  source     text,
  created_at timestamptz not null default now(),
  constraint suppression_kind_hash_key unique (kind, value_hash)
);

-- ---------------------------------------------------------------------------------------------
-- Ops: cost ledger and caches
-- ---------------------------------------------------------------------------------------------

create table provider_call (
  id              uuid primary key default gen_random_uuid(),
  ts              timestamptz not null default now(),
  provider        text not null,
  adapter         text not null,
  adapter_version text not null,
  capability      text not null,
  purpose         text not null,
  campaign_id     uuid references campaign (id) on delete set null,
  org_id          uuid references org (id) on delete set null,
  stage           text,
  units           numeric not null default 0 check (units >= 0),
  unit_type       text not null,
  est_usd         numeric not null default 0 check (est_usd >= 0),
  actual_usd      numeric check (actual_usd >= 0),
  request_hash    text not null,
  cache_hit       boolean not null default false,
  status          text not null check (status in ('ok', 'error', 'fallback', 'budget_blocked')),
  error_class     text,
  latency_ms      integer not null default 0 check (latency_ms >= 0),
  external_run_id text
);
create index provider_call_ts_idx on provider_call (ts);
create index provider_call_campaign_idx on provider_call (campaign_id, ts) where campaign_id is not null;
create index provider_call_provider_idx on provider_call (provider, ts);
create index provider_call_external_run_idx on provider_call (external_run_id) where external_run_id is not null;

-- Content-addressed caches used by the gateway (key = sha256 of adapter | params | request;
-- for LLM calls that covers model | prompt_version | schema | input). Upserts use ON CONFLICT (key).
create table llm_cache (
  id         uuid primary key default gen_random_uuid(),
  key        text not null unique,
  value      jsonb not null,
  created_at timestamptz not null default now(),
  expires_at timestamptz
);
create index llm_cache_expires_idx on llm_cache (expires_at) where expires_at is not null;

create table serp_cache (
  id         uuid primary key default gen_random_uuid(),
  key        text not null unique,
  value      jsonb not null,
  created_at timestamptz not null default now(),
  expires_at timestamptz
);
create index serp_cache_expires_idx on serp_cache (expires_at) where expires_at is not null;

-- ---------------------------------------------------------------------------------------------
-- updated_at triggers
-- ---------------------------------------------------------------------------------------------

create trigger org_set_updated_at before update on org for each row execute function public.set_updated_at();
create trigger campaign_set_updated_at before update on campaign for each row execute function public.set_updated_at();
create trigger eval_item_set_updated_at before update on eval_item for each row execute function public.set_updated_at();
create trigger provider_route_set_updated_at before update on provider_route for each row execute function public.set_updated_at();
create trigger model_route_set_updated_at before update on model_route for each row execute function public.set_updated_at();
create trigger social_profile_set_updated_at before update on social_profile for each row execute function public.set_updated_at();
create trigger domain_fact_set_updated_at before update on domain_fact for each row execute function public.set_updated_at();
create trigger person_set_updated_at before update on person for each row execute function public.set_updated_at();
create trigger contact_point_set_updated_at before update on contact_point for each row execute function public.set_updated_at();
create trigger campaign_org_set_updated_at before update on campaign_org for each row execute function public.set_updated_at();
create trigger lead_set_updated_at before update on lead for each row execute function public.set_updated_at();
create trigger manual_task_set_updated_at before update on manual_task for each row execute function public.set_updated_at();

-- ---------------------------------------------------------------------------------------------
-- Row-level security (any Postgres). RLS is on for every table; table owners bypass it, so the
-- pipeline and the console connecting as the owner (local Docker user "bizhack", Supabase
-- "postgres") see everything. Every other role sees only what a policy grants it (the Supabase
-- overlay below; least-privilege app roles can get theirs in a later migration).
-- ---------------------------------------------------------------------------------------------

alter table org enable row level security;
alter table source_record enable row level security;
alter table org_identifier enable row level security;
alter table org_text enable row level security;
alter table icp enable row level security;
alter table condition enable row level security;
alter table persona_pack enable row level security;
alter table campaign enable row level security;
alter table campaign_spec enable row level security;
alter table eval_set enable row level security;
alter table eval_item enable row level security;
alter table eval_run enable row level security;
alter table provider_route enable row level security;
alter table model_route enable row level security;
alter table page enable row level security;
alter table page_signal enable row level security;
alter table event_signal enable row level security;
alter table social_profile enable row level security;
alter table social_post enable row level security;
alter table domain_fact enable row level security;
alter table person enable row level security;
alter table contact_point enable row level security;
alter table verdict enable row level security;
alter table evidence enable row level security;
alter table campaign_org enable row level security;
alter table lead enable row level security;
alter table manual_task enable row level security;
alter table suppression enable row level security;
alter table provider_call enable row level security;
alter table llm_cache enable row level security;
alter table serp_cache enable row level security;

-- ---------------------------------------------------------------------------------------------
-- Supabase overlay (optional). Applies only when the Supabase roles anon / authenticated /
-- service_role all exist; on vanilla Postgres it is skipped with a notice. The console role
-- "authenticated" reads a fixed set of tables, drafts campaigns and works the manual queue;
-- "anon" gets nothing. Explicit grants, because Supabase's default grants are broader; RLS stays
-- the primary gate.
-- ---------------------------------------------------------------------------------------------

do $supabase$
begin
  if (select count(*) from pg_roles where rolname in ('anon', 'authenticated', 'service_role')) < 3 then
    raise notice 'Supabase roles not present: skipping the Supabase grants and policies';
    return;
  end if;

  revoke all on all tables in schema public from anon, authenticated;
  grant usage on schema public to authenticated, service_role;
  grant all on all tables in schema public to service_role;

  grant select on campaign, campaign_spec, campaign_org, org, verdict, evidence, person, contact_point, lead,
    manual_task to authenticated;
  grant insert, update on campaign, manual_task to authenticated;
  -- Cost columns only, for v_campaign_spend (security_invoker); request hashes and run IDs stay service-only.
  grant select (ts, provider, stage, campaign_id, units, unit_type, est_usd, actual_usd, cache_hit, status)
    on provider_call to authenticated;

  create policy campaign_read on campaign for select to authenticated using (true);
  create policy campaign_insert_draft on campaign for insert to authenticated with check (status = 'draft');
  create policy campaign_update_draft on campaign for update to authenticated
    using (status = 'draft') with check (status = 'draft');
  create policy campaign_spec_read on campaign_spec for select to authenticated using (true);
  create policy campaign_org_read on campaign_org for select to authenticated using (true);
  create policy org_read on org for select to authenticated using (true);
  create policy verdict_read on verdict for select to authenticated using (true);
  create policy evidence_read on evidence for select to authenticated using (true);
  create policy person_read on person for select to authenticated using (true);
  create policy contact_point_read on contact_point for select to authenticated using (true);
  create policy lead_read on lead for select to authenticated using (true);
  create policy manual_task_read on manual_task for select to authenticated using (true);
  create policy manual_task_insert on manual_task for insert to authenticated with check (true);
  create policy manual_task_update on manual_task for update to authenticated using (true) with check (true);
  create policy provider_call_campaign_read on provider_call for select to authenticated
    using (campaign_id is not null);
end;
$supabase$;
