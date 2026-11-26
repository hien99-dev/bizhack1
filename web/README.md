# BizHack web console

Next.js 16 (App Router, Cache Components + Partial Prerendering), TypeScript strict, Tailwind v4,
shadcn/ui (new-york, neutral + indigo accent), TanStack Table v8, Recharts (shadcn chart), sonner,
next-themes, react-hook-form + zod. Data: a server-only `DataSource` with two implementations —
seeded **mock** data, or **Postgres** (any PostgreSQL 16+ with the BizHack schema; the same
connection string works for the local docker-compose database, a managed Postgres or Supabase).

## Quick start (mock data, no database)

```bash
cd web
npm install
npm run dev                  # http://localhost:3000 (runs gen:seeds first)
```

## Local quick start on Postgres (real pipeline data)

From the repo root:

```bash
docker compose up -d db                       # postgis/postgis:16-3.4 on 127.0.0.1:54330
# no compose plugin? the README at the repo root has the equivalent `docker run`
cd pipeline
export DATABASE_URL=postgresql://bizhack:bizhack@localhost:54330/bizhack
uv run bizhack db migrate                     # db/migrations, tracked in schema_migrations
uv run bizhack db seed-routes                 # provider_route / model_route from gateway/routes.yaml
uv run bizhack db seed-demo                   # optional: fictional demo campaigns for all 11 countries
uv run bizhack worker commands                # executes what the console queues (start, pause, release…)

cd ../web
cp .env.example .env.local                    # then set DATA_SOURCE=postgres
npm run build && npm run start                # or: npm run dev
```

`.env.local` for the local database:

```bash
DATA_SOURCE=postgres
DATABASE_URL=postgresql://bizhack:bizhack@localhost:54330/bizhack
```

Pipeline actions (Start, Pause, Resume, Mark as done, Release N, re-run an org from a stage, and the
S0 compile after a campaign is saved) are rows in the `command` outbox table. The console shows them
as **queued** (header pill, disabled primary button, polling every 3 s) until
`bizhack worker commands` has set the row to `done` or `failed`; then the campaign status updates.
Without a running worker the commands simply stay queued. Approve / back to draft, budget and target
limits, lead QA and status (also in bulk), the manual queue, provider and model route toggles, ranks
and caps, and workspace settings are written directly.

## Environment

| Variable | Default | What |
|---|---|---|
| `DATA_SOURCE` | `mock` | `mock` (in-memory demo data, resets on restart) or `postgres`. Server-only, read at runtime. |
| `DATABASE_URL` | — | Required for `postgres`, e.g. `postgresql://bizhack:bizhack@localhost:54330/bizhack`. |
| `DATABASE_SSL` | `disable` for localhost, else `prefer` | `disable` \| `require` \| `prefer` \| `verify-full`. An explicit `?sslmode=` in the URL wins over the default. |
| `DATABASE_POOL_MAX` | `5` | Max pooled connections per server process. |
| `DATABASE_PREPARE` | `true` | Set `false` behind a transaction pooler (PgBouncer, Supabase Supavisor on :6543). |
| `AUTH_MODE` | `none` | `none` (bind to localhost / a private network) or `basic` (HTTP Basic auth in `proxy.ts`). |
| `BASIC_AUTH_USER`, `BASIC_AUTH_PASSWORD` | — | Required for `AUTH_MODE=basic`; without them the console answers 503 (fails closed). The user name is recorded as `command.created_by` (`console:<user>`). |
| `MOCK_LATENCY_MS` | `120` | Mock only: simulated latency per call (0 disables). |
| `NEXT_PUBLIC_DISPLAY_TZ` | `Europe/Belgrade` | Time zone for absolute dates and per-day spend buckets. |

## Checks

```bash
npm run lint && npx tsc --noEmit && npm run build
npm run gen:seeds -- --check   # CI: fail if lib/seed/generated is stale vs the repo YAML
npm run e2e:postgres           # against `npm run start -- -p 3111` in postgres mode (see the script header)
```

If `tsc` reports errors under `.next/types`, the generated route types are stale: run `npx next typegen`.

## Reference data never drifts

`scripts/gen-seeds.mjs` (runs before `dev` and `build`) generates `lib/seed/generated/*.json` and
`keys.ts` from the pipeline's source of truth: `lexicons/countries.yaml` (country packs, including the
S1 discovery `areas`), `icp_nace.yaml`, `personas.yaml`, `paths.yaml`,
`conditions/kids_family_events.yaml` and `pipeline/src/bizhack/gateway/routes.yaml`. Country codes,
ICP keys and persona keys are typed from it. In Postgres mode routes are read from the
`provider_route` / `model_route` tables (seeded from the same YAML by `bizhack db seed-routes`).

## Layout

| Path | What |
|---|---|
| `app/(console)/…` | Console routes inside the app shell (sidebar, top bar, ⌘K) |
| `proxy.ts` | Auth gate (Next 16 `proxy` convention, Node.js runtime) |
| `components/ui/*` | shadcn/ui primitives (do not fork casually) |
| `components/app/*` | Shared app components (PageHeader, StatTile, badges, DataTable, LiveRefresh, …) |
| `lib/types.ts` | Domain types mirroring `db/migrations` (snake_case) |
| `lib/data/source.ts` | The `DataSource` contract |
| `lib/data/postgres.ts`, `lib/data/pg.ts` | Postgres implementation (views `v_campaign_summary`, `v_lead_list`, `v_org_list`, `v_campaign_funnel`, `v_campaign_spend` + base tables) and the connection pool |
| `lib/data/mock*.ts` | Mock implementation and its seeded demo data |
| `lib/data/actions.ts` | Server Actions over the DataSource (client-callable) |
| `lib/commands.ts` | Pipeline command (outbox) labels and helpers |
| `lib/format.ts` | Number / money / date formatters |
| `lib/status.ts`, `lib/tiers.ts` | Status and tier metadata (labels, icons, tones) |
| `lib/chart.ts` | Fixed colours per stage / provider / tier for charts |
| `lib/countries.ts`, `lib/seed/*` | Country packs (and areas), ICPs, personas, lexicon preview, routes — typed wrappers over the generated seeds |

## Conventions

- **Data**: Server Components call `getDataSource()` (or `loadCampaign` / `loadOrg`, request-deduped).
  Client Components call the Server Actions in `lib/data/actions.ts`; they return
  `{ ok, data } | { ok: false, error }` — show `error` in a toast or inline.
- **SQL**: parameterised postgres.js tagged templates only; sort columns come from allow-lists in
  `lib/data/postgres.ts`; pagination, filters and sorting happen in SQL.
- **Live data**: `<LiveRefresh>` re-renders a page's Server Components every 10 s while a campaign is
  running and the tab is visible (every 3 s while a command is queued), with "Updated Xs ago".
- **Cache Components**: uncached data must sit under a `<Suspense>` (or a `loading.tsx`). Keep the
  page header outside the boundary so it lands in the static shell. Don't call `Date.now()` /
  `Math.random()` while rendering Server Components; use `<RelativeTime>` (client) instead.
- **Errors**: `error.tsx` receives `{ error: unknown, retry }` — use `<RouteError>`.
- **Design**: one accent (`primary` / `brand`), semantic `success | warning | danger` soft tokens for
  badges, borders over shadows, `text-page-title` / `text-section-title` / `text-label` /
  `text-mono-sm` utilities. Status = icon + label; tiers always show their code.
- **Local-language text**: render with `lang` (`countryLang(country, script)`); show the Latin
  transliteration and English translation next to originals (`<OrgName>`, `<EvidenceQuote>`).
- **Keyboard**: ⌘K / Ctrl+K or `/` palette, `g` then `c/l/o/s` to navigate, `c` new campaign,
  ⌘B sidebar. Show shortcuts with `<KeyboardShortcut>`.
