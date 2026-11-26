# BizHack lead-gen engine: architecture and build plan

## Context
This is a greenfield project; `/root/BizHack` is empty. We need a system that takes three inputs:
- a **country**, selectable in the UI;
- an **ICP**: a type of business, school or org;
- a **variable natural-language condition**, e.g. "runs events for kids or families".

It then discovers the orgs, evaluates the condition on each org's website and social media, and finds decision-makers with emails. Output is a lead list with evidence. Later it also produces AI-drafted emails that a human sends; nothing is sent automatically.

Constraints from the user:
- Markets: ALL Balkan countries from day one: RS, HR, BA, ME, MK, SI, AL, XK, BG, GR, RO. Each is implemented as a **country pack** (registers, scripts, lexicon, dates, phone region, persona titles, portals, free-mail domains) and selectable in the UI. BG/GR/RO research is in `docs/research/04-*`.
- Volume: 5k–50k orgs scanned per month.
- Stack: Python + **any PostgreSQL 16+ with PostGIS + pg_trgm** (local Docker Postgres, or Supabase / any managed Postgres via connection string) + Next.js. No Supabase-specific features are required.
- Apify is optional; OpenRouter is available.
- KPI: cost per usable lead.
- Legal: noted only, not engineered (see the Legal notes section).
- Free-mail contacts: kept, but flagged.
- LinkedIn: switchable between Apify cookie-less actors and Google X-ray with a manual queue.

The plan rests on 23 research and fact-check agents plus a 7-agent architecture panel. All prices were verified on 2026-11-25. The raw research currently sits in `/tmp/claude-0/` and session tool-results, so copying it into `docs/research/` is step 1 of Phase 0.

## Core recommendation, in one paragraph
Build a **pay-late funnel**. Free government registries and open data form the org universe; Google-derived data is bought cheaply (DataForSEO) only for private venues. Each website is crawled once with a self-hosted crawler. A deterministic multilingual keyword prefilter runs before a cheap Balkan-strong LLM, and stronger models handle only uncertain cases. Facebook/Instagram scraping is bought only for orgs whose website is missing or inconclusive. People are found from websites and registries first, then Google X-ray and LinkedIn actors. Emails are verified only for qualified orgs. The whole thing runs on one Python codebase and one Supabase Postgres, which also serves as the job queue and cost ledger, with a thin Next.js app on top.

**Cost.** Vendor spend comes to about $3–6 per 1,000 orgs scanned, against about $70–80 per 1k for an "Apify for everything" approach. At 50k orgs/month that is roughly **$400/month all-in versus about $4k+**. Apify stays in the stack only for what it is cheapest at: the IG profile scraper, the SERP actor, FB-events actors and LinkedIn actors.

## Pipeline (per campaign; universe and crawl cache shared across campaigns)

| # | Stage | Primary | Fallback | Runs when | ≈Cost |
|---|---|---|---|---|---|
| S0 | **Campaign compile** | Frontier LLM turns ICP into NACE/KD/NKD codes, DataForSEO categories, Overture/OSM tags and registry selectors. It turns the condition into a lexicon (Cyrillic, Latin and ASCII-folded), a rubric, a JSON schema and few-shots, and the personas into local titles (ravnatelj, direktor/direktorka, upravnik, menadžer marketinga, muzejski pedagog…). A human approves it in the UI. | Hand-edited YAML templates | Once per campaign | <$1 |
| S1 | **Universe build** (shared per country × ICP class) | Non-Google base: registries, Overture Places (DuckDB; the Meta bridge gives FB page IDs), OSM, Wikidata. **Live Google Maps: Apify `kaix/google-maps-places-scraper`** ($0.06–0.08/1k places + Apify compute ≈ $0.11–0.17/1k all-in; free category/website filters, filtered rows not billed; auto-splits city polygons; 99.7% run success). Run one job per municipality polygon with local-language terms per country pack. | (2) DataForSEO **Google Maps SERP** Standard queue (live, non-Apify, ~$0.6/1k searches). (3) DataForSEO Business Listings, used for **sizing/counts only**: Balkan data is ~180 days old, ~yearly for kindergartens, play centres and clubs. (4) alfalfa actor (hot standby). (5) scraperlink, the '$0.25/1K' actor: really $0.45 on Starter, $0.25 only on the $999 plan, blocked on Free, no category filter, so ≈$0.8–0.9 per 1k useful places. Tertiary fallback. (6) compass, break-glass only. (7) Self-hosted gosom fast mode stays **dormant**: about $0 cash, but 30–60 h build + 3–8 h/month upkeep. Revive only if (1)–(2) fail the bake-off, prices jump >5×, or volume exceeds ~1M places/month. | Refresh: registries per cadence; Maps sweeps per campaign or quarterly | ≈$0.1–0.3/1k |
| S2 | **Entity resolution + priors** | cyrtranslit (not Unidecode) plus a fold producing both đ→dj and đ→d; legal-form stripping; phonenumbers E.164; idna/punycode for .срб; pg_trgm + rapidfuzz + PostGIS. Registry IDs are golden keys. Name alone never merges an org. | LLM for gray-zone pairs (org data only) | Each new source record | ~$0.05/1k |
| S3 | **Free signal harvest** | Ticket and venue portals (Ulaznice.hr, tickets.rs, planplus.rs, Gigs Tix HTML; later mojekarte.si, kupikartu.ba), registry text (HR association goals and target groups, RS APR NGO areas), JSON-LD Events found while crawling. These boost priors and supply pre-qualified orgs. | Entrio data partnership (one feed covering HR/BA/SI/RS/ME) | Weekly, shared | $0 |
| S4 | **Prioritised release** | Orgs are released in batches by `priority = p_qual / est_cost`, with signal-hit orgs first. Universes under ~5k orgs are scanned fully. Stops at lead target, budget cap or exhaustion. | Manual `release N` | Per campaign | $0 |
| S5 | **Fetch + extract** (crawl once) | Crawlee for Python HttpCrawler. Pages: homepage plus the top-scored sitemap/anchor URLs from the path lexicon (dogadjaji, događanja, radionice, kalendar, za-decu/djecu, kontakt, o-nama, uprava, tim…), at most 6 requests per org. One pass extracts trafilatura text, JSON-LD (extruct), socials, emails, phones and registry IDs. Text is cached for 90 days in Supabase Storage. | Local Playwright, then Cloudflare Browser Run, then Jina Reader | Released orgs with a real domain; FB/IG-only "websites" go to S8 | ~$0.05/1k + VM |
| S6 | **Prefilter + evidence bundle** | Lexicon matcher (pyahocorasick/regex) on transliterated, folded text. A strong signal is a STRONG phrase or audience + activity terms within 25 tokens. Negative terms are applied (autokamp, OPG, dečji meni). The bundle is ±400-char snippets plus H1–H3 plus JSON-LD events, at most ~3k tokens. | bge-m3 embeddings for long zero-hit pages | Every org with text; 3% random audit of skipped orgs | $0 |
| S7 | **LLM qualification** | `z-ai/glm-5.3-flash` via OpenRouter ($0.12/$0.38 per M tokens; best cheap model on EuroEval sr/hr/sl/sq) with few-shot examples, strict JSON schema and reasoning off. Every evidence quote is **verified deterministically** against the source text. YES requires dated evidence within the recency window. NO requires at least 6 months of dated coverage; otherwise the verdict is UNCERTAIN. | Schema failure goes to gemini-3.1-flash-lite. Escalation (≤15%) goes to the eval winner of Gemini 3.6 Flash, Haiku 5.5 (high effort) and GLM with reasoning on. | Strong hit, or weak hit with a good prior | ~$0.3–2/1k |
| S8 | **Social resolution + evidence** (gated) | Profiles: website links, then Overture/OSM/Wikidata IDs, then the SERP query `site:instagram.com "<name>" <city>` (Apify scraperlink, $0.50/1k, `limit=10`). Matches are accepted only on link-graph evidence: the site links the profile, the bio links the domain, or the phone matches. IG: Meta Business Discovery (free), then apify/instagram-profile-scraper ($0.0023/profile, includes about 12 posts). FB: ScrapeCreators (~$0.0075/org, credits never expire). | Apify FB posts/pages actors; scrapegeist page-events lever | No or thin website, UNCERTAIN verdict, or social-first ICPs (malls, play centres, ME); stops at the first confident verdict | ~$2.3–3.7/1k |
| S9 | **People** (qualified orgs only) | Waterfall: (1) registry representatives (HR Registar udruga "Osobe" table, HR MZO school principals, RS APR per-entity lookup, HR sudreg APEX via headless Playwright); (2) LLM extraction from kontakt/tim/uprava pages and annual-plan PDFs; (3) **LinkedIn provider, switchable per campaign**: `xray` (search API + manual UI queue) or `apify` (harvestapi linkedin-profile-search-by-name, $0.004/search + $0.002/profile; company-employees for persons #2–3). Target: 1 head + up to 2 personas per org. | Topograph API (ME/MK/AL), manual research task | Qualified orgs only | ~$0.005–0.01/org |
| S10 | **Email + tiering** | Order: emails the org published (site, registry, FB About), then a pattern learned from the domain plus fold variants, then verification (Reoon pay-as-you-go ~$1/1k, catch-all detected per domain). | Pay-on-success finders (Icypeas/Hunter) as an optional provider | People from S9 | ~$0.003–0.01/org |
| S11 | **Lead assembly + QA + export** | Dedupe across campaigns and chain branches, apply the suppression list, run a QA sampler (5% plus all escalated YES verdicts, pausing if precision < 0.9), export to CSV/Sheets or the app. | — | — | $0 |
| R1 | **Reverse FB-events channel** (lever, off by default) | Apify alfalfa/facebook-events-scraper ($2.7–3 per 1k events) over a lexicon × cities matrix; an LLM classifies each organiser as ICP, venue or agency | Official actor ($10–13/1k) | Low hit rate, a small universe, or seasonal peaks; hard cap per campaign | $20–40 per 1k pre-qualified orgs |

**Contact tiers**, reported per tier and never blended (the user chose "flag free-mail"):
- **A1**: named decision-maker plus their own verified work email, published by the org.
- **A2**: same, but the email is pattern- or finder-derived and verified.
- **B1**: named decision-maker plus a verified org-domain role mailbox (e.g. ured@).
- **B2**: named decision-maker plus an org-published free-mail address (flagged).
- **C**: named decision-maker plus phone or LinkedIn only.
- **D**: org-level contact only.

**Discovery by ICP class (RS/HR/ME)**
- **Public institutions** come from registries.
  - HR: Ministry of Finance budget-users register; Ministry of Education school and kindergarten lists (926 primary schools, 910 with principal name); museum register; library lists.
  - RS: Ministry of Culture datasets on data.gov.rs; connected-schools XLSX; APR open-data API.
  - ME: DataForSEO + Overture + OSM. The universe is small, so scan all of it.
- **NGOs and clubs**:
  - HR: Registar udruga, daily, 42.9k active associations, 24k of which mention kids/family/youth. Its Osobe table has 126k named representatives.
  - RS: APR `/ngo` API.
  - Only about 3% have websites, so they qualify on registry text plus FB/IG, and their contacts are mostly B2.
- **Private venues** (malls, hotels, play centres): DataForSEO backbone plus planplus.rs, plus registers for IDs and size. They are IG-first in RS and ME.
- **BG / GR / RO** (research: `docs/research/04-bg-gr-ro-country-packs.md`):
  - **BG**: the Registry Agency deed JSON (`portal.registryagency.bg/CR/api/Deeds/{EIK}`) is free and gives named representatives with roles. It throttles at about 2–3 requests/minute, so use it only for qualified orgs. **Chitalishta** (3,597 community cultural centres) are the flagship ICP: the karta.narodnichitalishta.bg API gives chair/secretary names on 98–100% of records and email on 97%, but that email is 99% free-mail (abv.bg), so expect B2-tier leads. The museum register XLSX lists directors for 97% of museums. Use the official info-{code}@edu.mon.bg mailbox for schools (shared domain). Social channel: Facebook first.
  - **GR**: mm.sch.gr units API (5.5k kindergartens and 4.5k primary schools, with email and coordinates; principals not public). Diavgeia gives named signers for 5.4k public bodies and full-text decisions, which act as dated kids-event evidence. The GEMI Open Data API (key by application) gives persons and roles for private ICPs. Associations have no free source of representatives. Greek hosts often block non-GR IPs, so use GR egress.
  - **RO**: the richest free bulk data. ONRC open data gives legal representatives for 99.6% of active companies (not sole traders). Join it with ANAF/MF taxpayer files (CAEN, phone), SIIIR schools and the NGO register (purpose text drives the prefilter). School directors change on 2027-01-01, so re-confirm then. Yahoo dominates public-institution email.
  - **Models**: GLM-5.3-Flash ranks #1 on Greek and Romanian and stays the primary for Bulgarian too, but always run it few-shot. Gemini Flash is the escalation model for person extraction.
- **Pitfalls**:
  - **Shared hosts** (skole.hr, wixsite, blogspot, municipal portals) and shared phones must never be sole merge keys. A regression test checks that the MZO school list keeps 926 separate orgs.
  - Serbian public institutions publish in Cyrillic, so dedupe Cyrillic/Latin twin pages.
  - Some government hosts geo-block; test reachability from the VM in Phase 0 and add a €5–10 regional egress VPS only if needed.

**Campaign model**: a campaign is {country, ICP(s), condition, personas, lead_target, budget, recency window, LinkedIn mode, levers}.
- S0 shows a universe size and max-feasible-leads estimate before running. Balkan universes are small (e.g. RS malls ≈185–300), so the UI proposes expansions instead of overspending.
- A new condition on an already-crawled universe re-runs only S6–S7 on cached text, at about $0.3–0.5 per 1k with no re-crawl.
- Verdicts are reused only on an exact condition hash, or when the user explicitly chooses to reuse.

## System architecture
**Repo**: a monorepo with these top-level parts:
- `pipeline/`: Python 3.12, uv, pydantic v2, psycopg3. Plain SQL, no ORM.
- `supabase/migrations/`: the single source of the schema. TS types are generated from it.
- `prompts/`: versioned prompts and schemas.
- `lexicons/`: seed BCMS/sl/mk/sq lexicons, path lexicon and the ICP→NACE map, taken from the research.
- `evals/`, `fixtures/`
- `web/`: the Next.js app.

**Orchestration: Procrastinate**, a Postgres-native task queue, on Supabase over the session pooler.
- Why: state change and enqueue commit in one transaction, there is no extra infrastructure, and every job is visible in SQL.
- Rejected:
  - Temporal and Prefect: too heavy for short, idempotent jobs.
  - Celery + Redis: an extra broker, and no transactional enqueue.
  - Apify as orchestrator: lock-in and markup.
- How it runs:
  - Each org follows a state machine in `campaign_org.status`.
  - Jobs carry IDs only and work in batches: 50 orgs per crawl job, 20 per LLM job, 200 profiles per Apify run.
  - Transitions are compare-and-set, and writes are upserts.
  - A reaper re-queues stuck rows.
  - External runs (Apify, DataForSEO) store their run ID before polling, so a restart never pays twice.

**Provider gateway** (kept simple for v1):
- Each capability (Discovery, Registry, Fetch, Render, SERP, SocialProfile, SocialEvents, PersonSource, LinkedIn, EmailVerify, EmailFind, LLMTask) has ranked adapters configured in `provider_route` and `model_route` tables. Switching provider or model is a data change; that is how the LinkedIn `xray`/`apify` switch works.
- Every call goes through the same path: cache, then a per-campaign and per-provider daily cap check, then retries with backoff, then fallback to the next adapter. Each call is logged to the `provider_call` ledger with estimated and actual cost.
- Apify runs pass `maxTotalChargeUsd`.
- A daily canary on fixtures auto-disables broken adapters.
- Deliberately deferred: atomic hierarchical budget reservations and Thompson sampling. The red-team showed they are overbuilt at about $3 per 1k variable spend.

**Database portability (user requirement: must run on a local Postgres too).** Postgres is the contract, and Supabase is just one host.
- **Migrations** move to `db/migrations/` as plain SQL. Role-dependent bits (RLS policies for `authenticated`/`anon`) are guarded so they apply cleanly on vanilla Postgres. `supabase/migrations` stays only as a link for the Supabase CLI.
- **Migration runner:** `bizhack db migrate|status` applies the files in order, tracked in `schema_migrations` under an advisory lock, against any `DATABASE_URL`.
- **Local dev:** a `docker-compose.yml` runs `postgis/postgis:16-3.4`, and `bizhack db seed-demo` loads demo data.
- **Page text and blobs** go behind a `BlobStore` interface. The default stores gzip-compressed text in a Postgres table; filesystem and S3-compatible backends (Supabase Storage, Hetzner Object Storage) are optional.
- **Web ↔ pipeline commands** go through a Postgres outbox table `command`, which workers consume via LISTEN/NOTIFY. This removes any need for Supabase Realtime or a separate API service in v1.
- **Web data layer:** a `PostgresDataSource` (server-only SQL driver) replaces the supabase-js data source. The same connection string works for local Postgres and Supabase.
- **Auth** is pluggable: `none` for local, basic-auth, or an OAuth/Supabase-Auth provider later.
- **Live updates** come from polling or server-sent events, not Supabase Realtime.

**Key tables** (any Postgres; if hosted on Supabase, pin eu-central-1):
- Org layer:
  - `org` (name_orig, script, name_latn, fold keys, country, icp_class, legal_form, website site_key, geom, parent_org_id)
  - `org_identifier` ((scheme, value) PK: HR_OIB, RS_MB/PIB, FB_PAGE_ID, GMAPS_CID, OVERTURE_GERS, WIKIDATA…)
  - `source_record` (adapter, payload, licence)
  - `org_text`
- Crawl and social: `page` (Storage key, content_hash, kind, expires_at), `page_signal`, `social_profile` (match_method/score), `social_post`, `event_signal`.
- Campaigns:
  - `campaign`; `campaign_spec` (versioned compiled ICP map, lexicon, rubric, persona map)
  - `campaign_org` (status, priority, verdict_id, cost_usd)
  - `verdict` (unique on org, condition_hash, evidence_hash, prompt_version) and `evidence` (url, quote_orig, quote_en, date, verified)
- People and contacts: `person` (name, role_norm, persona, source_url, linkedin_url, last_confirmed), `contact_point` (channel, value, email_class, provenance, source_url, verify_status, tier), `domain_fact` (MX, catch_all, email_pattern).
- Output: `lead` (tier, qa_status, export status), `manual_task` (LinkedIn/manual queue), `suppression`.
- Ops: `provider_call` (ledger), `provider_route`, `model_route`, `llm_cache`, `serp_cache`, `eval_item`, `eval_run`.

**LLM routes** (code refers to task names, never model IDs):

| Task | Primary | Fallback / escalation |
|---|---|---|
| qualify | glm-5.3-flash, pinned to ≥2 fp8 endpoints with structured outputs (no China hosts) | gemini-3.1-flash-lite |
| qualify_escalate | eval winner of Gemini 3.6 Flash, Haiku 5.5 high and GLM with reasoning on | — |
| extract_people | gemini-3.1-flash-lite or glm | — |
| compile | frontier model | — |
| vision (posters) | gemini-3.1-flash-lite, downscaled ≤384px | — |
| draft_email (later) | escalation-tier model, in the org's language and script | — |

Model churn to plan for:
- GPT-5-nano leaves OpenRouter on 2026-12-11.
- Gemini 3.6/3.8 Flash prices double on 2027-01-01.
- Gemini 3.1 Flash-Lite may shut down from 2027-05-07.

A monthly eval (~$5) re-checks routes. BYOK through OpenRouter avoids the 5.5% fee.

**Next.js app** (feasible and recommended). **Design requirement (user): modern UI with best UI/UX practices**, using a consistent design system (shadcn/ui + Tailwind tokens, light/dark), keyboard-first flows (command palette, QA hotkeys), skeletons/optimistic updates, clear empty and error states, accessible (WCAG AA) and responsive. Next.js, shadcn/ui, TanStack Table, Supabase Auth, generated types.
- **Rule**: the app never calls vendors and never runs pipeline logic. It reads RLS views and sends commands through a small FastAPI command API, which enqueues Procrastinate jobs. Supabase Realtime drives live campaign progress.
- v1 screens: campaign wizard (country select, ICP, condition, personas, target, budget, LinkedIn mode); compiled-spec review and approve with universe size; run dashboard (funnel, spend, ETA); leads table with tier, evidence quotes and links, and CSV export.
- v2 screens: org explorer and re-run; QA/eval labelling with hotkeys; LinkedIn manual queue; provider and lever toggles.
- v3 screens: CRM-lite (lead status pipeline) and **AI email drafts** grounded in stored evidence, in the org's language and script (Cyrillic for RS public institutions). A human copies or sends them.

**Deployment**:
- Postgres: local Docker (`postgis/postgis:16-3.4`) for dev and single-box deployments, or managed Postgres such as Supabase Pro (eu-central-1), Hetzner-hosted Postgres or Neon, via `DATABASE_URL`.
- One Hetzner VM (4 vCPU / 8 GB, about €35–40) running Docker Compose: workers (ingest, crawl, browser, llm, social, io), FastAPI and Caddy. A second VM is added at about 50k orgs/month.
- Next.js is self-hosted on the VM or on Vercel Pro.
- Sentry, structlog and Grafana Cloud on free tiers; Healthchecks.io for crons.
- GitHub Actions runs ruff, pyright and tests, then deploys over ssh.

## Cost model (corrected by the red-team; re-measured in Phase 0)
Per 1k orgs scanned:

| Line | Cost |
|---|---|
| Discovery (kaix live Maps + free registries) | $0.1–0.3 |
| Crawl | $0.05 |
| LLM qualification | $0.26 |
| Escalation | $0.16–1.8 |
| Social (60% gated) | $2.3–3.7 |
| Misc | $0.1 |
| **Total** | **≈ $3.2–6.2** |

Per qualified org, the lead stage costs ≈ $0.005–0.01. Optional extras: Apify LinkedIn by-name adds $0.006 per person, and finders add $0.009 per found email.

Fixed monthly cost: ≈ $90–110 at 10k orgs, ≈ $190–210 at 50k. That covers Supabase, the VM(s) and Apify Free or Starter.

| Monthly | 10k scanned | 50k scanned |
|---|---|---|
| All-in total | ≈ $130–170 | ≈ $380–450 (pessimistic ~$700) |
| Same volume, "Apify for everything" (GMaps with contacts + brute-force FB/IG + LinkedIn employees) | ≈ $800+ | ≈ $4,000+ |

Cost per lead at a 10% qualification rate:
- Extended tiers (A1–B2): ≈ $0.15–0.35.
- Strict tiers (A1–A2, the decision-maker's own verified email): ≈ $0.4–1.7, because many NGOs use free-mail and many Serbian firms have no own domain.

**The real costs are engineering and human QA/labelling, not vendors.**

## Roadmap (1–2 engineers; vertical slice first)
- **Phase 0, foundations and measurement (2 weeks)**
  - Scope:
    - Copy the research into `docs/research/`.
    - Schema and migrations; Procrastinate; gateway skeleton and ledger.
    - Normalisation library with tests.
    - Adapters for one pilot country (registries, Overture/OSM, DataForSEO).
    - A 500-org coverage sample measuring website, social and own-domain rates.
    - **Discovery bake-off** (under $20 + $50 DataForSEO deposit): the same category × municipality cells through kaix, DataForSEO Maps SERP, Business Listings and scraperlink. Cells: RS Novi Sad kindergartens, HR Zagreb sports clubs, BA Sarajevo play centres, ME Podgorica/Budva hotels, MK Skopje kindergartens, AL Tirana / XK Prishtina malls + cultural centres, plus one city each in BG, GR and RO. Measure recall vs registries, website/phone fill, freshness, duplicates and real cost per useful place. Details: `docs/research/raw/05-gmaps-source-decision.json`.
    - A 150-org labelled eval set, then a model bake-off (GLM vs Gemini 3.1 Flash-Lite vs Haiku 5.5 vs DeepSeek pinned).
  - Exit:
    - Coverage table per ICP.
    - Model routes chosen with YES precision ≥ 0.90 and recall ≥ 0.80, parse failures ≤ 1% and quote verification ≥ 95%.
    - Cost model within ±30% of plan.
- **Phase 1, thin vertical slice (3–4 weeks)**
  - Scope:
    - Pilot: one country × one ICP you choose. Suggested: RS cultural institutions, or HR museums, libraries and cultural centres.
    - Stages: S0 compile, S2, S4 simple batches, S5–S7, S9 steps 1–2, S10, S11 CSV.
    - Next.js v1 screens.
  - Exit:
    - At least 150 leads, or the feasibility maximum.
    - QA of 100 leads: qualification precision ≥ 90%, person-role-org correctness ≥ 90%, delivered emails valid or org-published ≥ 90%.
    - Ledger within ±10% of vendor dashboards.
- **Phase 2, social + full people waterfall (3–4 weeks)**
  - Scope:
    - S8 cascade.
    - Registry Playwright adapters (RS APR, HR sudreg).
    - LinkedIn switch (xray and apify) with an A/B report.
    - S3 portals; canaries and alerts.
    - Next.js v2 screens.
  - Exit:
    - An NGO/club campaign delivers named representatives.
    - Social stage costs ≤ $4 per 1k at measured gating.
    - Adapter failure fails over automatically.
- **Phase 3, scale + yield levers (2–3 weeks)**
  - Scope:
    - Second VM.
    - R1 reverse FB events with caps.
    - Condition re-evaluation on cache.
    - Second country.
  - Exit:
    - At least 2.5k orgs/day sustained.
    - A new condition on a cached universe costs ≤ $1 per 1k.
- **Phase 4, CRM-lite + AI drafts (3–4 weeks)**
  - Scope: lead pipeline statuses; evidence-grounded draft editor in the local language and script; native-speaker template review.
  - Exit: at least 80% of drafts accepted without edits.
- **Then** add countries one at a time (SI/XK/BA/MK/AL). Each needs register adapters, a lexicon and a ≥150-item eval (no Mistral for Macedonian).

## Top risks → mitigations
- **Coverage of small Balkan venues is unmeasured.** Mitigation: Phase-0 recall audit; registries first; fallback GMaps adapters.
- **Fragile scrapers and community actors** (alfalfa and scrapegeist have about 50 users each; the sudreg actor has 1; Gigs Tix is migrating to Entrio). Mitigation: two or more ranked adapters per capability, canaries, fixture tests, own Playwright adapters for registers.
- **Model churn and price shocks.** Mitigation: route tables, a monthly eval and pinned providers.
- **Low strict-email yield.** Mitigation: tier reporting, pattern + verify, finders as an option.
- **Small universes.** Mitigation: feasibility estimate in S0 and suggested expansions.
- **Entity-resolution errors** (eponymous schools, shared hosts). Mitigation: cannot-link rules, site_key and regression tests.
- **Stale registry names** (HR school lists are a May 2025 snapshot). Mitigation: confirm against the website when the source is more than 12 months old; show last_confirmed.

## Legal notes (parked per user; revisit before outreach at scale)
- The email "tiers" by country found in research:
  - Croatia: B2B email to legal persons is exempt from consent; sender identity and an opt-out are still required.
  - Slovenia: OK for addresses the org itself published.
  - Kosovo: public-source contact data is permitted.
  - Serbia: the laws conflict (Advertising Act Art. 63(5) vs Electronic Communications Act Art. 148).
  - ME, MK, AL, BA: treated as opt-in.
  - GDPR Art. 14 notices apply in HR and SI; LinkedIn's ToS bans scraping.
- Cheap hygiene is built in anyway because the product needs it:
  - per-contact source URL (also used as evidence);
  - a suppression list;
  - no storage of national IDs or home addresses from registries (no product value);
  - EU-region DB.
- Not built: policy engine, TTL purges, EU-only LLM routing. These can be added later behind `provider_route` / `model_route` flags.

## Verification
- **Unit tests**:
  - normalisation: Cyrillic↔Latin, đ→dj/d, Macedonian digraphs, punycode .срб;
  - lexicon recall on seed positives (≥0.97);
  - quote verifier;
  - email pattern generator;
  - personal-ID checksum detector (OIB ISO 7064, JMBG), not digit-count rules, which break HR/ME phone numbers;
  - entity-resolution regression: the MZO list stays 926 orgs.
- **Adapter contract tests** replay recorded fixtures in CI. A daily 06:00 canary runs against known live entities.
- **Eval harness** (`uv run pipeline evals run --route qualify`): precision, recall, parse failures and quote-verification rate per language group (sr-Cyrl, sr-Latn/cnr, hr). A route is promoted only after a passing run.
- **End-to-end**: `docker compose up` for workers and API, and `pnpm dev` for `web/`. Create a campaign in the UI, approve the spec, run a 300-org probe, then check that:
  - the funnel counts and ledger match the vendor dashboards (±10%);
  - human QA of 100 leads passes Phase-1 exit criteria;
  - CSV export contains tier, evidence URLs and quotes.
- **Chaos check**: disable the primary LLM and SERP routes; the pipeline must continue on fallbacks.

## To settle during Phase 0 (not blocking the plan)
- What do you sell to these orgs? This sets the personas and the draft copy.
- The first pilot: country × ICP × condition × lead target.
- Monthly budget ceiling.
- Who labels the eval data as a native speaker (about 10–20 hours to start)?
- Accounts: Apify plan and OpenRouter (credits or BYOK).
- Any relationship with Entrio or another ticketing platform?
