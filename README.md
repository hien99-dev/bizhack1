# BizHack

BizHack is a lead-generation engine for 11 Balkan markets: RS, HR, BA, ME, MK, SI, AL, XK, BG, GR and RO
(see [Country packs](#country-packs)).
Given a **country**, an **ICP** (type of business, school or org) and a **natural-language condition**
(for example "runs events for kids or families"), it builds the org universe from registries and open
data, crawls each website once, and runs a cheap multilingual keyword prefilter (Cyrillic, Greek, Latin
and ASCII-folded). It then qualifies orgs with a Balkan-strong LLM, checking every evidence quote against
the source, and finds decision-makers with tiered, verified emails (A1–D). One Python codebase and one
PostgreSQL database (local Docker or any managed Postgres, e.g. Supabase) hold the job queue, cost
ledger and data, with a thin Next.js app on top. The
approved architecture, cost model and roadmap are in [docs/PLAN.md](docs/PLAN.md). What the MVP
does today, how to run it, the pilot results and the next steps are in [docs/MVP.md](docs/MVP.md).

## Repo layout

```
docs/
  PLAN.md                 approved architecture + roadmap
  MVP.md                  MVP: run it locally, pilot results (quality + cost), limitations, next steps
  pilot/                  pilot lead exports (*.csv are gitignored: real contact data)
  research/               research and fact-check artifacts (lexicons, URL patterns, data model, prices)
pipeline/                 Python 3.12+ package (uv project)
  pyproject.toml, uv.lock
  src/bizhack/
    normalise/            text (Cyrillic/Greek->Latin, đ->dj|d folding; greek.py ELOT 743, bulgarian.py
                          Streamlined 2009, romanian.py comma-below + mojibake), names, org names + legal
                          forms, web (site_key, shared hosts, social handles), phone (E.164),
                          ids (OIB/JMBG/PIB/MB, EIK/EGN, AFM, CUI/CNP), dates (+ Orthodox Easter)
    countries/            country packs: loader, models and cross-file checks for lexicons/countries.yaml
    lexicon/              S6 prefilter: condition matcher (AUD/ACT/STRONG/NEG), evidence snippets,
                          quote verifier, page selection, personas, ICP->NACE map
    email/                extraction, classification, shared institutional domains, patterns + fold
                          variants, Reoon verifier, MX lookup, contact tiering (A1..D)
    gateway/              provider gateway: routes.yaml, cache, budget caps, retries/fallback,
                          circuit breaker, provider_call ledger; adapters for OpenRouter, Apify, Serper
    db/                   async psycopg pool, migration runner, route seeding, demo data, `bizhack db`
                          CLI, Procrastinate app (Postgres job queue)
    storage/              BlobStore: Postgres table `blob` (gzip, default) or filesystem
    commands/             web -> pipeline command outbox: handlers, worker (`bizhack worker commands`)
    compile/ discovery/   S0-lite campaign spec; S1 Google Maps sweeps (Apify kaix) + S2 org resolution
    crawl/ qualify/       S5 polite crawl + page store; S6 prefilter + S7 LLM verdicts with verified quotes
    social/ people/       S8-lite Instagram profiles + posts; S9 named people + persona matching
    contacts/ leads/      S10 email classification, MX, tiers; S11 lead rows + CSV export
    campaign/             the MVP runner (run_campaign), runtime wiring, worker plugin, `bizhack campaign`
    cli.py                `bizhack` CLI root; packages mount their own sub-apps
  tests/                  pytest suite (test_<module>_*.py; `db`-marked tests need Docker)
    conftest.py           shared Postgres fixtures (pg_server, pg_url, pg_url_supabase, pg_conn, pg_fresh_db)
lexicons/                 seed data: countries.yaml (11 country packs), conditions/kids_family_events.yaml,
                          paths.yaml, personas.yaml, icp_nace.yaml
db/migrations/            the single source of the schema: plain SQL for any Postgres 16+ (PostGIS + pg_trgm)
supabase/migrations       symlink to ../db/migrations (Supabase CLI only)
docker-compose.yml        local Postgres (service `db`, postgis/postgis:16-3.4, 127.0.0.1:54330)
prompts/ evals/ fixtures/ (empty) versioned prompts, eval sets, recorded adapter fixtures
web/                      (empty) Next.js app
.env.example              every environment variable the pipeline reads
```

## Dev setup

Requirements: [uv](https://docs.astral.sh/uv/), and Docker if you want the database tests to run.

```bash
cd pipeline
uv sync                                   # creates .venv with runtime + dev deps from uv.lock
uv run pytest -q                          # full suite; DB tests start a throwaway PostGIS container
uv run pytest -q -m "not db"              # everything except the Docker-backed schema tests
uv run ruff check src tests && uv run ruff format --check src tests
```

How the database tests run (marker `db`; fixtures in `tests/conftest.py`, reuse them in new tests):

- `pg_server` (session) starts ONE throwaway `postgis/postgis:16-3.4` container on a random
  `127.0.0.1` port and migrates a template database with `bizhack.db.migrate` on vanilla Postgres
  (no Supabase roles). The container is removed at the end of the session.
- `pg_url` (session): a migrated vanilla database shared by the session. Clean up what you insert.
- `pg_conn` (function): a connection to `pg_url` that is rolled back after the test.
- `pg_fresh_db` (function): factory `pg_fresh_db(migrated=True)` -> URL of a private database (a
  copy of the migrated template, or empty with `migrated=False`), dropped after the test.
- `pg_url_supabase` (session): the schema migrated with the Supabase roles `anon`, `authenticated`,
  `service_role` present (exercises the guarded Supabase overlay; `tests/test_db_schema.py`).
- Without Docker on `PATH` they skip cleanly. `BIZHACK_TEST_PG_IMAGE` overrides the image (it needs
  PostGIS and pg_trgm).

Unit tests make no network calls: HTTP is mocked with respx and DNS through an injected resolver.
`tests/test_integration_contracts.py` checks the cross-module contracts without Docker:
- the SQL CHECK vocabularies match the Python types that write them;
- the ledger columns match `provider_call`;
- every adapter in `routes.yaml` can be built;
- lexicon and email use the shared normaliser;
- every country pack is consistent with the schema, the lexicon files, email and normalise. That covers
  country codes, scripts, ID schemes, lexicon groups, persona packs, maps terms for every ICP, and the
  free-mail and shared institutional domains.

## Environment

Copy `.env.example` and fill in what you need. Empty values count as unset.

```bash
cp .env.example pipeline/.env              # read by bizhack.gateway.Settings (cwd = pipeline/)
set -a; . pipeline/.env; set +a            # bizhack.db (pool, Procrastinate) reads the process env only
```

| Variable | Used by | Notes |
|---|---|---|
| `DATABASE_URL` | db pool, Procrastinate, `bizhack db`, worker | local: `postgresql://bizhack:bizhack@localhost:54330/bizhack`; managed: a **session-mode** URL |
| `DB_POOL_MAX_SIZE`, `QUEUE_POOL_MAX_SIZE` | db | defaults 5 and 3 connections per process |
| `BLOB_STORE`, `BLOB_DIR` | storage | `postgres` (default, table `blob`) or `filesystem` (root `BLOB_DIR`, default `<repo>/.data/blobs`) |
| `BIZHACK_MIGRATIONS_DIR` | `bizhack db` | defaults to `<repo>/db/migrations` |
| `BIZHACK_ALLOW_REMOTE_RESET` | `bizhack db reset` | `1` allows resetting a non-local host |
| `BIZHACK_COMMAND_PLUGINS` | `bizhack worker commands` | extra modules that register command handlers |
| `BIZHACK_ENV_FILE` | `bizhack campaign`, campaign runner | .env file with provider keys (default `pipeline/.env`; empty = none, which the test suite sets) |
| `OPENROUTER_API_KEY`, `OPENROUTER_BASE_URL` | gateway `openrouter` adapter | LLM routes (`qualify`, `qualify_escalate`, `extract_people`, `compile`) |
| `APIFY_TOKEN` | gateway `apify_actor`, `apify_scraperlink_serp` | sent as a Bearer header; runs pass `maxTotalChargeUsd` |
| `SERPER_API_KEY` | gateway `serper` | SERP fallback |
| `REOON_API_KEY` | gateway `reoon` (`email_verify` route) | the key goes in the query string, so keep the `httpx` logger at WARNING |
| `DATAFORSEO_LOGIN`, `DATAFORSEO_PASSWORD`, `SCRAPECREATORS_API_KEY`, `GOOGLE_API_KEY` | Settings | adapters not built yet |
| `COMPILE_MODEL` | routes.yaml `${COMPILE_MODEL}` | pins the frontier model for S0 compile |
| `BIZHACK_LEXICON_DIR` | lexicon | defaults to `<repo>/lexicons`; set it when running from an installed wheel |
| `BIZHACK_TEST_PG_IMAGE` | tests | Docker image for the DB tests |

The gateway registers an adapter only if its credentials are set. A route whose adapter is missing is
skipped, and the call falls back to the next route.

## Country packs

A campaign is always for one country. Everything country-specific that is data rather than code lives in
**`lexicons/countries.yaml`**, one entry per country. `bizhack.countries` loads it as validated, read-only
`CountryPack` models:

```python
from bizhack.countries import check_country_packs, get_pack

gr = get_pack("GR")
gr.lexicon_groups                         # ['el', 'el_greeklish', 'intl'] -> compile_condition(country="GR")
gr.normalise_lang                         # 'el' -> to_latin / name_keys / classify_email / candidates lang=
gr.maps_terms("museum")                   # ['μουσείο', 'πινακοθήκη', 'mouseio', 'museum']
gr.channel_mode("cultural_centre", "public")   # 'website_first' (BG chitalishta: 'fb_first')
gr.domain_class("nip-x.thess.sch.gr")     # 'shared_institutional' ('freemail' | None)
check_country_packs()                     # [] when countries.yaml agrees with the other files and modules
```

### What a pack contains

| Field | Meaning | Must agree with |
|---|---|---|
| `code`, `name` | ISO 3166-1 alpha-2 (XK = Kosovo); English and native names | SQL `country ~ '^[A-Z]{2}$'` columns |
| `languages`, `scripts` | ISO 639 languages and ISO 15924 scripts (`Latn`, `Cyrl`, `Grek`), main one first | `org.script` / `page.script` CHECK (`detect_script`) |
| `phone_region` | libphonenumber region | `normalise.phone.TARGET_REGIONS` |
| `lexicon_groups` | condition term groups for the S6 prefilter | `country_groups[code]` in `lexicons/conditions/*.yaml` |
| `date_languages` | languages `normalise.parse_dates` must read | `normalise.dates` |
| `persona_pack` | title → persona/tier pack | `countries` in `lexicons/personas.yaml` |
| `freemail_extra` | national free-mail / ISP domains (never pattern-learned) | `email.lexicons.FREEMAIL_DOMAINS` |
| `shared_institutional_domains` | shared school / government domains: one host per org, never "own domain", never guessed | `normalise.web.SHARED_HOSTS` and `email.institutional` (same country) |
| `id_schemes` | `org_identifier.scheme` golden keys, `<CODE>_<NAME>` | SQL scheme pattern; every `normalise.ids.RegistryScheme` is declared |
| `registry_sources` | registers and open data: kind (`bulk`, `per_entity_api`, `headless`, `open_data`), licence, whether it names persons, ICPs seeded | ICP keys in `lexicons/icp_nace.yaml` |
| `event_portals` | reverse-discovery portals and which party they name | – |
| `channel_priority` | evidence channel order per ICP class with per-ICP overrides; LinkedIn strength; reach | ICP keys |
| `egress_hint` | where fetchers must run from; hosts that block, need a browser or need TLS care | – |
| `maps_search_terms` | Maps / SERP terms per ICP and language tag, always including the main language and script | exactly the ICP keys of `icp_nace.yaml` |
| `legal_note`, `notes` | parked legal notes and free-form caveats | – |

Code that is per language rather than per country lives in the modules: transliteration (`normalise`:
Serbian/Macedonian via cyrtranslit, Bulgarian Streamlined 2009, Greek ELOT 743, Romanian comma-below
letters), legal-form tables (`normalise.orgname`), ID checksums (`normalise.ids`), date formats and
Orthodox Easter (`normalise.dates`), name rules such as Greek surname gender and Greeklish
(`normalise.names`, `email.patterns`). `IcpEntry.national_codes` in `icp_nace.yaml` holds national
activity codes (BG KID-2025, GR ΚΑΔ, RO CAEN Rev.2/Rev.3) next to NACE.

### The 11 packs

| Pack | Languages | Scripts | `normalise_lang` | Lexicon groups | ID schemes |
|---|---|---|---|---|---|
| RS Serbia | sr, hu, bs | Cyrl, Latn | sr | BCMS union + hu | RS_MB, RS_PIB |
| HR Croatia | hr, it | Latn | – | BCMS union | HR_OIB, HR_MBS |
| BA Bosnia and Herzegovina | bs, hr, sr | Latn, Cyrl | – | BCMS union | BA_JIB, BA_MBS |
| ME Montenegro | cnr, sr, bs, sq | Latn, Cyrl | me | BCMS union + sq | ME_PIB |
| MK North Macedonia | mk, sq | Cyrl, Latn | mk | mk, sq | MK_EMBS, MK_EDB |
| SI Slovenia | sl, it, hu | Latn | – | sl | SI_MS, SI_DS |
| AL Albania | sq, el | Latn | – | sq | AL_NIPT |
| XK Kosovo | sq, sr, tr | Latn, Cyrl | – | sq + BCMS union | XK_NUI, XK_FISCAL |
| BG Bulgaria | bg, tr, ru | Cyrl, Latn | bg | bg, bg_latn, ru | BG_EIK, BG_NEISPUO, BG_CHITALISHTE_REG, BG_MPES_REG |
| GR Greece | el, en | Grek, Latn | el | el, el_greeklish | GR_AFM, GR_GEMI, GR_MM_SCH_CODE, GR_DIAVGEIA_UID |
| RO Romania | ro, hu, de | Latn | ro | ro, hu | RO_CUI, RO_ONRC_REG, RO_EUID, RO_SIIIR, RO_NGO_REG, RO_ISIL |

"BCMS union" means the groups sr_latn, sr_cyrl, ijekavian_cyrl, hr, bs_cnr and ascii_variants. Every
pack also gets `intl`. The evidence behind the data is in `docs/research/02-balkans-*` (the first eight)
and `docs/research/04-bg-gr-ro-country-packs.md` (BG, GR, RO; its native-review VERIFICATION sections
override the research text).

### Adding a country

1. **Research first.** Collect registers and open data, school/NGO lists, free-mail and shared
   institutional domains, ID formats and checksums, legal forms, persona titles, event portals,
   a native-reviewed condition lexicon with NEG terms, and egress constraints. Add the file under
   `docs/research/`.
2. **Normalise** (only if the language or script is new). Add the transliteration table by hand,
   because there are no new dependencies and Unidecode is wrong for these scripts. Then extend
   `text.LANGS`, the legal forms in `orgname.py`, the ID validators and `RegistryScheme` in `ids.py`,
   the date formats, `phone.TARGET_REGIONS`, and any shared hosts in `web.SHARED_HOSTS`.
3. **Condition lexicon.** Add the language's term groups to `lexicons/conditions/kids_family_events.yaml`
   and a `country_groups` entry. Bump the condition `version` when compiled terms change, because it
   is part of the compiled fingerprint.
4. **Personas, paths and ICPs.** Add a `countries.<CODE>` block to `personas.yaml`, add the language's URL
   slugs to the `paths.yaml` categories, and, where needed, add `name_terms` and `national_codes` to
   `icp_nace.yaml`.
5. **Email.** Add the free-mail domains to `email.lexicons.FREEMAIL_DOMAINS` and the shared institutional
   domains to `email.institutional` (with the same country code and an `unlinked` rule).
6. **The pack.** Add the entry to `lexicons/countries.yaml`, with `maps_search_terms` for every ICP key,
   and map the main language in `countries.model._NORMALISE_LANG` if normalise has a table for it.
7. **Schema.** Country codes and schemes are pattern checks, so they need no migration. A new script
   (a new `detect_script` value) needs a new migration that re-adds `org_script_check` and
   `page_script_check`. Never edit an applied migration.
8. **Check.** Run `check_country_packs()`, which should return `[]`, then
   `uv run pytest -q tests/test_countries_packs.py tests/test_integration_contracts.py tests/test_db_schema.py`.
   The contract tests fail on any drift between the pack, the lexicon files, email, normalise and the SQL.

## Database

Postgres is the contract; Supabase is just one host. Everything runs on any PostgreSQL 16+ that
provides the `postgis` and `pg_trgm` extensions, reached through `DATABASE_URL`.

### Local quickstart

```bash
docker compose up -d db                    # postgis/postgis:16-3.4 on 127.0.0.1:54330, volume bizhack_pgdata
export DATABASE_URL=postgresql://bizhack:bizhack@localhost:54330/bizhack
cd pipeline
uv run bizhack db migrate                  # apply db/migrations/*.sql in order
uv run bizhack db seed-routes              # provider_route / model_route from gateway/routes.yaml
uv run bizhack db seed-demo                # optional: fictional demo data for the console
uv run bizhack worker commands             # consume console commands (LISTEN + polling)
```

Without the compose plugin, this is the equivalent container:

```bash
docker run -d --name bizhack-db-1 --restart unless-stopped -p 127.0.0.1:54330:5432 \
  -e POSTGRES_USER=bizhack -e POSTGRES_PASSWORD=bizhack -e POSTGRES_DB=bizhack \
  -v bizhack_pgdata:/var/lib/postgresql/data --shm-size 256m postgis/postgis:16-3.4
```

### `bizhack db` commands

| Command | What it does |
|---|---|
| `bizhack db migrate [--dry-run]` | applies pending files in version order under a session advisory lock, each in its own transaction (a file whose first lines contain `-- bizhack:no-transaction` runs statement by statement), and records version, name, sha256 checksum and timing in `schema_migrations`. It refuses to run if an applied file changed or went missing. `--dry-run` lists pending files only |
| `bizhack db status [--check]` | lists every migration as `applied`, `pending`, `changed` or `missing`. `--check` exits 1 unless all are applied |
| `bizhack db reset --yes [--no-migrate]` | drops the `public` and `extensions` schemas (all data) and re-migrates. Local hosts only, unless `BIZHACK_ALLOW_REMOTE_RESET=1` |
| `bizhack db seed-routes [--keep-toggles] [--prune]` | upserts `routes.yaml` (llm chains go to `model_route`, other capabilities to `provider_route`). `--keep-toggles` keeps console edits to `enabled` and `rank`; `--prune` deletes rows of seeded chains that are no longer in the YAML. `bizhack.db.routes.load_route_overrides(conn)` reads the tables back for `RouteTable.with_overrides()` |
| `bizhack db seed-demo [--reset]` | loads the fictional demo dataset: 3 campaigns (RS running, HR done, GR paused), 60 orgs in Latin, Cyrillic and Greek, 26 leads across tiers A1–D including flagged free-mail, and 200 `provider_call` rows over 14 days. Demo rows are marked, so `--reset` never touches real data |

Every command takes `--database-url`. Without it they use `$DATABASE_URL`, then `DATABASE_URL` from
`pipeline/.env`. The password is never printed.

### Managed Postgres (Supabase, Neon, Hetzner, ...)

- Set `DATABASE_URL` and nothing else. Enable `postgis` and `pg_trgm` first if the host requires it.
  The init migration installs them into an `extensions` schema when it can, and adds `extensions` to
  the database `search_path`.
- Use a **session-mode** connection: the direct host, or Supabase's session pooler on port 5432.
  `LISTEN bizhack_command` (the command worker), advisory locks (`db migrate`) and Procrastinate all
  need one. Transaction-mode poolers (port 6543) silently drop LISTEN.
- Role-specific statements are guarded. The Supabase overlay (grants and RLS policies for
  `authenticated`; `anon` gets nothing) runs only when `anon`, `authenticated` and `service_role`
  exist. On vanilla Postgres it is skipped with a notice. RLS is enabled on every table; owners bypass
  it, so the pipeline and console connect as the owner.
- On Supabase the migrations can also be applied with `supabase db push` (`supabase/migrations` links
  to `db/migrations`). Use one method per database: `bizhack db migrate` tracks `public.schema_migrations`,
  the Supabase CLI tracks its own table.

### Console contract (migration `..._0006_console.sql`)

- `campaign` gains:
  - `max_people_per_org` (1–3, default 2) and `duplicated_from`;
  - `areas text[]` (cities or municipalities for S1 discovery) and `max_places` (discovery cap).
- `command`: the web -> pipeline outbox.
  - Kinds: `campaign.compile|start|pause|resume|release|cancel` and `org.rerun_stage`. Every command
    needs `campaign_id`; `org.rerun_stage` also needs `org_id`.
  - Status moves `pending -> running -> done|failed`, with `attempts`, `error` and `result`.
  - An AFTER INSERT trigger runs `pg_notify('bizhack_command', id)`.
- `app_settings`: a single row of workspace defaults (budgets, alert threshold, default country,
  recency, LinkedIn mode, QA sample rate and precision).
- `blob`: BlobStore objects (gzip `content`; `size_bytes` and `sha256` describe the uncompressed
  bytes; `expires_at`).
- Views (all `security_invoker`):
  - `v_campaign_summary`: campaign columns plus org/lead/spend stats, `leads_by_tier`,
    `cost_per_lead_usd`, `progress`, `budget_used` and `last_activity_at`.
  - `v_lead_list`: lead, org, person and best contact, plus `email`, `phone`, `is_freemail`,
    `evidence_count` and the top quote.
  - `v_org_list`: one row per org × campaign membership (`is_latest_membership` gives one row per
    org), with socials, identifiers, `source_kinds`, the verdict and `evidence_count`.
  - The exact column lists are pinned in `pipeline/tests/test_db_console.py`.
- `leads_counted` counts `lead.counted`. S11 sets it for the leads that count toward `lead_target`
  (one per org when `lead_unit = 'org'`).

### Command worker (`bizhack worker commands [--once]`)

- The worker claims commands with `FOR UPDATE SKIP LOCKED`. Each handler runs in a transaction that
  commits together with `status = 'done'`.
- `CommandError` fails a command at once. Any other exception is retried up to `--max-attempts`, with
  a backoff. Commands left `running` by a dead worker are reaped.
- Built-in handlers:
  - pause, resume and cancel change `campaign.status`; cancel also fails the campaign's other
    pending commands;
  - start sets the status to `running` and then calls the registered campaign runner;
  - release N moves the top-N candidates by priority to `released`;
  - `org.rerun_stage` resets one org to the stage's entry status;
  - compile is a placeholder until a handler is registered (`bizhack.campaign.commands` registers
    the real one: `compile_campaign_spec`, payload `{areas, max_places, llm_extra_terms}`).
- Extending it:
  `from bizhack.commands import register_handler, register_campaign_runner`. The worker imports
  `bizhack.campaign.commands` when that module exists, plus the modules in `BIZHACK_COMMAND_PLUGINS`
  and `--plugin`.
- Runners must return quickly, for example by enqueueing Procrastinate jobs. Alternatively, register
  with `background=True`: the worker then runs the runner as a task and stores its outcome in
  `command.result.runner_outcome`.

Notes on the migrations:

- **`..._0005_country_packs.sql`** widens the init checks for the 11 country packs:
  - `org.script` and `page.script` accept `Grek`.
  - The `person.full_name` digit-run guard starts at 10 digits, so the Bulgarian EGN is caught too.
  - It also documents the country and scheme vocabularies as column comments.
  - `tests/test_integration_contracts.py` reads the *effective* checks (init plus later
    `alter table ... add constraint`). New vocabulary needs a new migration in the same style.
- **`..._0003_procrastinate.sql`**:
  - It is the output of `uv run procrastinate schema --read` for the locked version.
  - A unit test fails if the installed library's schema drifts. When it does, add an upgrade migration
    rather than editing this file.
  - After a procrastinate upgrade, re-run the DO block in `..._0004_procrastinate_rls.sql`.
- **Never edit an applied migration.** `bizhack db migrate` compares checksums and stops. Add a new
  file instead; on a local database you can use `bizhack db reset --yes`.
- **Starting a Procrastinate worker:** `uv run procrastinate --app bizhack.db.queue.app worker`

## Running the MVP (RS pilot)

See also [docs/MVP.md](docs/MVP.md): the console flow, the offline demo (`pipeline/scripts/offline_worker.py`),
the live results and the exact pilot commands.

One command runs the whole MVP chain for a campaign; every stage keeps its state in Postgres, so a
re-run continues where the last one stopped and never repeats a paid call that already succeeded.

```
S0 compile   ICP -> Maps search terms (country pack), condition -> lexicon (kids_family_events
             [+ --llm-terms]), personas -> local titles                       -> campaign_spec vN
S1 discover  one Apify kaix/google-maps-places-scraper run per area x ICP     -> org, source_record,
S2 resolve   dedupe on site_key / E.164 phone / place_id / name+geo            org_identifier, contact_point,
             (never on name alone)                                             social_profile, campaign_org
S4 release   candidates in priority order, --batch per round, whenever the crawl queue is empty
S5 crawl     robots-aware httpx: homepage + sitemap + <=5 selected pages      -> page, page_signal, blob
S6/S7        prefilter bands + evidence bundle -> GLM 5.3 flash (Gemini fallback), quotes verified
                                                                               -> verdict, evidence
S8-lite      Instagram (apify/instagram-profile-scraper) for orgs whose website gave no / an uncertain /
             a no_signal verdict, then re-qualify on bio + captions          -> social_profile, social_post
S9 people    LLM extraction (qualified orgs only) + personas.yaml matching    -> person
S10 contacts org-published emails, classification, MX (no paid verifier)     -> contact_point.tier
S11 leads    best person x best contact (T1 before T2), CSV export            -> lead
```

```bash
docker compose up -d db                     # or the docker run fallback above
export DATABASE_URL=postgresql://bizhack:bizhack@localhost:54330/bizhack
cd pipeline
uv run bizhack db migrate && uv run bizhack db seed-routes --keep-toggles --prune
# pipeline/.env: OPENROUTER_API_KEY=... and APIFY_TOKEN=... (never printed)

uv run bizhack campaign create --country RS --icp play_centre --icp hotel \
    --area "Novi Sad" --area Beograd --condition "runs events or activities for kids or families" \
    --target 50 --budget 3 --max-places 150 --linkedin off
uv run bizhack campaign run <id>            # id or a unique prefix; Ctrl-C pauses, re-run resumes
uv run bizhack campaign status <id>         # funnel, verdicts, leads by tier, spend by stage
uv run bizhack campaign export <id> --out leads.csv
uv run bizhack campaign list
```

- `campaign create` stores the campaign (status `draft`) and compiles spec v1 at once, printing the
  Maps terms, areas and discovery estimate. Default personas: `owner, head, manager` (T1) and
  `marketing_pr, sales, program_events, playroom_manager` (T2); override with `--persona` (repeat).
  Other options: `--recency`, `--max-people`, `--min-tier`, `--lead-unit`, `--daily-cap`, `--name`.
- `campaign run` options: `--stage <name>` (repeat; runs only those stages once and leaves the
  campaign status alone: compile, discover, release, crawl, qualify, social, people, contacts, leads),
  `--limit N` (full run: release at most N orgs, then pause; with `--stage`: N orgs per stage),
  `--batch N` (orgs released per round, default 25), `--llm-terms`, `--recompile`, `--rediscover`,
  `--no-social`, `--verify-emails` (needs `REOON_API_KEY`), `--yaml-routes`, `--json`, `-v`, `-q`,
  `--json-logs`. Progress is logged with structlog on stderr (`campaign.round`, `campaign.discovered`, ...).
- A full run ends with a campaign status: `done` (counted leads >= `lead_target`; with
  `lead_unit = 'org'` one lead per org counts), `budget_blocked` (spend reached `budget_usd`; raise it
  and run again), `exhausted` (no candidates left and nothing in flight), or `paused` (`--limit`,
  daily cap, an error or Ctrl-C). A pause or cancel sent from the console stops the run between stages.
- **Budget.** Every external call goes through the gateway, which checks the ledger against
  `campaign.budget_usd` before spending and writes one `provider_call` row per attempt. Discovery
  spends at most 40% of the budget (`levers.discovery_budget_usd` overrides that); every Apify run
  also passes `maxTotalChargeUsd`.
- **Routes.** The runner uses `routes.yaml` overridden by the `provider_route` / `model_route`
  tables. After editing `routes.yaml`, re-run `bizhack db seed-routes --keep-toggles --prune`: a changed
  model `reasoning` is a new row, and without `--prune` the stale row still wins. (`--yaml-routes`
  ignores the tables.) The qualify primary `z-ai/glm-5.3-flash` runs with `reasoning: {effort: low}`,
  because the live endpoint rejects reasoning off.
- **One runner per campaign** (a Postgres advisory lock). A second `run` (or a console start while
  the CLI runs) returns `already_running`.
- **From the console:** `uv run bizhack worker commands` picks up `campaign.start` / `campaign.resume`
  and runs the campaign as a background task (payload options `limit`, `batch_size`, `llm_extra_terms`,
  `recompile`, `rediscover`, `social`, `verify_emails`); the outcome lands in
  `command.result.runner_outcome`. `campaign.compile` compiles a new spec version.
- **Python:** `from bizhack.campaign import open_runtime, run_campaign, RunConfig`, then
  `async with open_runtime() as rt: await run_campaign(cid, db=rt.pool, gateway=rt.gateway)`.
  `tests/test_campaign_e2e.py` is the offline end-to-end test (respx-mocked Apify, Instagram,
  OpenRouter and websites).

What to expect without a paid verifier: org-published emails are tier C (work or role addresses) and
published free-mail is flagged (`email_class` `org_freemail` / `personal_freemail`); A1/B1 need
`--verify-emails`. Instagram text counts only for profiles that pass the link-graph check (the bio
links the site, the site links the profile, or a phone matches).

## Phase 0 status and next steps

**Built**, with unit tests:

- **Schema** (`db/migrations`, any Postgres 16+; runner `bizhack db migrate`):
  - 31 core tables with natural-key upserts, plus `command` (outbox), `app_settings` and `blob`.
  - Console views: `v_campaign_funnel`, `v_campaign_spend`, `v_lead_export`, `v_campaign_summary`,
    `v_lead_list` and `v_org_list`.
  - RLS on every table; the console role reads only the listed tables and views.
  - The Procrastinate queue.
- **Country packs** (`lexicons/countries.yaml`, `bizhack.countries`): all 11 markets, with
  cross-file checks (`check_country_packs`) and contract tests against the schema, lexicons, email and
  normalise.
- **Normalisation library**:
  - Cyrillic→Latin via cyrtranslit (never Unidecode), with both đ→dj and đ→d keys and Macedonian
    digraphs.
  - Hand-written tables for Bulgarian (Streamlined 2009) and Greek (ELOT 743, plus Greeklish
    variants). Romanian gets comma-below letters and mojibake repair, and there is homoglyph repair.
  - EIK/EGN, AFM and CUI/CNP checksums, BG/GR/RO legal forms and dates, and Orthodox Easter.
  - Legal-form stripping, punycode `.срб`, and shared-host-safe `site_key` (skole.hr, wixsite,
    Google Sites…).
  - E.164 phones, checksum-based OIB/JMBG/PIB/MB detection, and multilingual date parsing.
- **Prefilter lexicon engine (S6)**:
  - Aho-Corasick matching over normalised text, with AUD+ACT windows and NEG cancellation.
  - Evidence bundles and a cross-script quote verifier.
  - Page selection from `paths.yaml`, the persona title matcher and the ICP→NACE map.
  - Seed lexicons for sr/hr/bs/cnr/mk/sl/sq/bg/el/ro, plus hu, ru, Bulgarian Latin and Greeklish groups.
  - Stem markers (`*`) and `weak_only` terms.
- **Email (S10 core)**:
  - Obfuscation-aware extraction, plus classification into personal_work / role / org_freemail /
    personal_freemail.
  - Pattern inference with fold variants (Bulgarian and Greeklish spellings, Greek name aliases and
    surname genders), the Reoon verifier (wired into the gateway as `email_verify`), a free-mail
    policy, MX lookup and the A1–D contact tiers.
  - Shared institutional domains (edu.mon.bg, sch.gr, skole.hr, RO ISJ hosts, gov networks) that are
    never guessed or treated as an org's own domain.
- **Provider gateway**:
  - Route table (`routes.yaml`, overridable), per-capability caches (`llm_cache`/`serp_cache`), and
    campaign and provider-daily budget caps.
  - Tenacity retries that honour Retry-After, fallback chains, a circuit breaker, and one
    `provider_call` ledger row per attempt.
  - Adapters for OpenRouter (strict JSON schema), Apify actors (resumable runs) and SERP
    (Apify scraperlink, Serper).
- **DB helpers**: a lazy async pool and the Procrastinate app.

**Pending**, from PLAN.md Phase 0 onward:

- **Pilot-country discovery adapters**:
  - Registries: HR Registar udruga, MZO school lists, RS APR/NGO, data.gov.rs.
  - Overture Places (DuckDB) and OSM/Wikidata.
  - DataForSEO (Maps SERP, Business Listings), and the Apify Google Maps actor (kaix).
  - Then the discovery bake-off and the 500-org coverage sample.
- **Crawler (S5)**: Crawlee HttpCrawler with trafilatura/extruct extraction, the Playwright /
  Cloudflare / Jina fallbacks, and page storage in Supabase Storage.
- **S0 campaign compiler**: frontier-LLM compilation of ICP, condition and personas into a versioned
  `campaign_spec` with human approval, plus the prompts in `prompts/`.
- **Stage workers** on Procrastinate (S1–S11 state machine, reaper), the `linkedin_xray` adapter
  (routed but not registered), and the EU-only LLM endpoint for name-bearing calls.
- **Eval set**: 150 labelled orgs in `evals/` and the model bake-off harness
  (GLM vs Gemini Flash-Lite vs Haiku vs DeepSeek).
- **Next.js app** (`web/`): campaign wizard, spec review, run dashboard and leads table, plus a small
  FastAPI command API that enqueues jobs.
- **Ops**: CI (ruff, pyright, tests), adapter canaries and recorded fixtures.

Assumptions still to confirm against the live APIs:

- the Reoon status mapping;
- the scraperlink actor's input and output schema;
- Apify `usageTotalUsd` for pay-per-result actors;
- the DataForSEO and Overture category IDs in `icp_nace.yaml`;
- the Serbian MB checksum rule when the remainder is 10;
- the BG KID-2025 and GR ΚΑΔ 2025 activity codes in `icp_nace.yaml` (medium confidence in research 04).

## License

MIT. See [LICENSE](LICENSE).
