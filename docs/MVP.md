# BizHack MVP: Serbian play centres and hotels that run kids' and family events

Status on 2026-11-26:
- The MVP runs end to end. The console creates a campaign, the worker runs it, and the leads appear in the console and in a CSV.
- Two small live runs produced 12 real leads from 36 Google Maps places for $0.034 in total.
- The full pilot (below) has **not been run yet**. It spends real money (about $0.3–1, hard cap $4), so it needs the owner's go-ahead. The exact commands are in [Run the pilot](#run-the-pilot-real-spend).

## What the MVP does

You give it a country, one or more organisation types (ICPs), a plain-language condition and target personas. It returns a list of organisations that meet the condition, each with:
- the evidence (verbatim quotes from the organisation's own website or Instagram, with links);
- the best contact found;
- a contact tier.

Nothing is ever sent to anyone.

| Stage | What runs | Paid? |
|---|---|---|
| S0 compile | The ICP becomes local Google Maps search terms (country pack). The condition becomes the `kids_family_events` lexicon. Personas become local job titles (`lexicons/personas.yaml`). The spec is versioned in `campaign_spec`. | no |
| S1 discovery | Apify `kaix/google-maps-places-scraper` runs once per area × ICP. Places are upserted with dedupe (site key, E.164 phone, place id/cid, name + geo; never on name alone). | ~$0.13 per 1k places |
| S4 release | Orgs are released in priority batches until the lead target, the budget or the universe runs out. | no |
| S5 crawl | httpx, robots-aware. Homepage plus sitemap and links, up to 5 selected pages. Extracts text, headings, JSON-LD events, emails, phones and socials. JS-only sites keep their title and meta description. | no |
| S6 prefilter | Lexicon bands (strong / weak / none) and an evidence bundle of at most ~3k tokens. | no |
| S7 qualify | OpenRouter `z-ai/glm-5.3-flash` (reasoning low), with `gemini-3.1-flash-lite` as fallback. Strict JSON schema, few-shot prompt `prompts/qualify_v2.md`. Every quote is re-verified against the stored text. | ~$0.0005 per org |
| S8-lite Instagram | For orgs with an IG handle whose website gave no verdict: `apify/instagram-profile-scraper` (bio + ~12 posts), then the same qualification. | $0.0026 per run |
| S9 people | LLM extraction of named people and roles from contact/about/team pages and IG bios, matched to personas. | ~$0.0005 per org |
| S10 contacts | Org-published emails (Maps listing, pages, IG). Free-mail is flagged, with an MX check (no paid verifier in the MVP). Tiered by `email.tiering`. | no |
| S11 leads | Lead rows (best contact, tier, evidence), counted per org, then CSV export. | no |

Every external call goes through `bizhack.gateway`:
- it is logged in the `provider_call` ledger;
- it counts against the campaign's `budget_usd` cap;
- LLM answers are cached in `llm_cache`, so a re-run costs $0.

Contact tiers, from `docs/PLAN.md`:

| Tier | Meaning |
|---|---|
| A1 / A2 | Named decision-maker plus their own verified work email |
| B1 | Named decision-maker plus a role mailbox |
| B2 | Named decision-maker plus free-mail (flagged) |
| C | Named decision-maker plus phone only |
| D | Org-level contact only |

## Run it locally

Prerequisites: Docker, `uv`, Node 20+.

```bash
# 1. Database (PostGIS 16 on 127.0.0.1:54330, data in the named volume bizhack_pgdata)
cd /root/BizHack
docker compose up -d db
export DATABASE_URL=postgresql://bizhack:bizhack@localhost:54330/bizhack

# 2. Schema + provider/model routes (--keep-toggles keeps switches flipped in the console)
cd pipeline
uv sync
uv run bizhack db migrate
uv run bizhack db seed-routes --keep-toggles

# 3. Keys: pipeline/.env (gitignored), never commit it
#    OPENROUTER_API_KEY=...   APIFY_TOKEN=...

# 4. Console (production build, Postgres data source)
cd ../web
npm ci
DATA_SOURCE=postgres DATABASE_URL=$DATABASE_URL npm run build
DATA_SOURCE=postgres DATABASE_URL=$DATABASE_URL npm run start -- -p 3111   # http://localhost:3111

# 5. Worker: consumes the console's commands. THIS SPENDS MONEY on campaign.start / resume.
cd ../pipeline
uv run bizhack worker commands
```

Create a campaign in the console: **New campaign** (6 steps), then **Approve & start**.
- The console writes the campaign, spec v1 and two `command` rows (`campaign.compile`, `campaign.start`).
- The worker compiles spec v2 and runs S0..S11 in the background.
- The campaign page refreshes itself every 3–10 s.
- Pause, Resume and Cancel from the console take effect at the next stage boundary.

The CLI does the same without the console:

```bash
uv run bizhack campaign create --country RS --icp play_centre --icp hotel --area "Novi Sad" --area Beograd \
  --condition "runs events or activities for kids or families" --target 40 --budget 4 --max-places 250 \
  --persona owner --persona head --persona manager --persona marketing_pr --persona sales \
  --persona program_events --persona playroom_manager --linkedin off
uv run bizhack campaign run <id|prefix>          # Ctrl-C pauses; running it again resumes (no double spend)
uv run bizhack campaign status <id> [--json]
uv run bizhack campaign export <id> --out ../docs/pilot/<name>.csv [--min-tier C] [--mark-exported]
uv run bizhack campaign list
```

### Offline demo ($0, no keys, no network)

This exercises the whole wiring with recorded fixtures:
- the real runner, gateway, ledger and CSV;
- mocked Apify, OpenRouter and websites.

Use a **throwaway** database; the script refuses the compose DB on 54330.

```bash
docker run -d --name bizhack-test-offline -e POSTGRES_USER=bizhack -e POSTGRES_PASSWORD=bizhack \
  -e POSTGRES_DB=bizhack -p 127.0.0.1:55999:5432 postgis/postgis:16-3.4
export DATABASE_URL=postgresql://bizhack:bizhack@localhost:55999/bizhack
cd pipeline && uv run bizhack db migrate && uv run bizhack db seed-routes
BIZHACK_ENV_FILE= uv run python scripts/offline_worker.py &                # fixture-backed worker
cd ../web && DATA_SOURCE=postgres npm run start -- -p 3111 &              # needs a prior `npm run build`
PILOT_NAME="Offline demo" node scripts/pilot-create.mjs                   # drives the wizard in headless Chromium
node scripts/pilot-shots.mjs <campaign-id> offline light                  # screenshots -> web/.screenshots/
docker rm -f bizhack-test-offline                                         # when done
```

### Environment variables

| Where | Variable | Purpose |
|---|---|---|
| pipeline | `DATABASE_URL` | Any Postgres 16+ with PostGIS + pg_trgm. Resolved from an explicit value, then the environment, then `pipeline/.env`. |
| pipeline | `OPENROUTER_API_KEY` | S7 qualification and S9 people extraction (required for real runs) |
| pipeline | `APIFY_TOKEN` | S1 Google Maps (kaix) and S8 Instagram (required for real runs) |
| pipeline | `REOON_API_KEY` | Optional paid email verification (`--verify-emails`), needed for A1/B1 tiers |
| pipeline | `SERPER_API_KEY`, `DATAFORSEO_*`, `SCRAPECREATORS_API_KEY` | Optional fallbacks, not used by the MVP chain |
| pipeline | `BIZHACK_ENV_FILE` | Which .env to read. Default `pipeline/.env`; `""` reads none (tests and offline worker). |
| pipeline | `DB_POOL_MAX_SIZE` (5), `BLOB_STORE` (`postgres`/`fs`), `BLOB_DIR` | Pool size; where page text is stored |
| pipeline | `BIZHACK_COMMAND_PLUGINS` | Extra worker plugin modules (comma-separated) |
| web | `DATA_SOURCE` | `mock` (default, in-memory demo) or `postgres` |
| web | `DATABASE_URL`, `DATABASE_SSL`, `DATABASE_POOL_MAX`, `DATABASE_PREPARE` | Postgres connection (`DATABASE_PREPARE=false` for transaction poolers) |
| web | `AUTH_MODE` (`none`/`basic`), `BASIC_AUTH_USER`, `BASIC_AUTH_PASSWORD` | Console access (basic mode fails closed without credentials) |

## Pilot results

### What ran

| Run | Scope | Places | Qualified | Leads | Spend | Wall time |
|---|---|---|---|---|---|---|
| Live smoke 1 | RS play centres, Novi Sad, max 20 places | 20 | 7 | 7 (all D) | $0.0161 | 44 s |
| Live smoke 2 | RS play centres + hotels, Beograd, 8 places per ICP | 16 | 5 | 5 (all D) | $0.0179 | 61 s |
| **Live total** | | **36** | **12 (33%)** | **12** | **$0.0340** | |
| Offline wiring | Console wizard → command outbox → worker → runner → console → CSV (fixtures) | 5 | 2 | 3 rows (tier C, named owners) | $0 real | 3 s |

The planned pilot was RS, play centres + hotels, Novi Sad + Beograd, 250 places per run, target 40, budget $4. It was prepared and its UI automation was tested, but it was not started, pending approval of the spend. The 12 real leads are in `docs/pilot/rs-playcentres-hotels-leads.csv`. That file is gitignored because it holds real business contact data; never commit it.

### Quality audit (all 36 live orgs read by hand)

**Precision of YES verdicts: 11 / 12 = 92%.**
- Play centres: 11 / 11. Every one quotes birthday parties with animators, kids' workshops or a kids' play programme.
- Hotels: 0 / 1. Bali Colosseum Hotel qualified on "Restoran … sa mogućnošću organizovanja ručkova ili večera, svadbi, rođendana i ostalih slavlja". That is generic venue hire, not a kids' event. Prompt `qualify_v2` now rules this pattern out (rule 5 plus a fourth few-shot), but this has **not been re-validated live yet**.
- All 27 stored quotes verified verbatim against the stored page or post text.

**Recall: about 48%**, judged against each org's name and Maps category for play centres.
- 28 play-centre places were found. 3 are gaming rooms: "igraonica" also means a PlayStation/esports room, and Google types them as `video_arcade`.
- Of the remaining ~25 kids' venues, 11 qualified and about 12 were missed. Every miss had **no usable text**:
  - 2 sites are JS-only (Vite/React, empty `<body>`). **Fixed**: the extractor now keeps `<title>` + meta description. One of them reads "Rodjendaonica i igraonica u Novom Sadu. Proslave za decu uzrasta 1-9 godina. Animatori…".
  - 2 domains are dead (no DNS).
  - About 9 have no website and no Instagram handle on Maps. These are the biggest gap; see improvement 1.
- The 8 hotels: 1 false YES; the other 7 are correct no / no_signal (family rooms only, business events only, or no kids content).

**People and roles: 0 named people in the live runs**, so person/role correctness can't be measured yet.
- Play-centre sites and Instagram bios rarely print a titled person, and S9 only calls the LLM next to a persona title.
- On fixtures, S9 extracts and matches correctly: owner T1, play-centre manager T2, and an Instagram-bio owner.

**Emails and tiers: tiers are correct for all 12 leads.**
- All are D (org-level), because no named person was found.
- 9 leads have an email:
  - 7 are free-mail (gmail/yahoo), correctly flagged `org_freemail`;
  - 2 are on the org's own domain (one role mailbox, one personal work mailbox).
- 3 leads are phone-only.
- 100% of contacts were published by the organisation itself, on its site or Maps listing.

**Sample evidence** (verbatim, verified):
- Star Kids Igraonica (Novi Sad): "Proslave rođendana traju 2,5 sata i zatvorenog su tipa." and "obezbedili smo lavirint, tobogane, trambolinu, različite animacije i radionice"
- Igraonica Toy & Joy: "kompletna animacija sa kostimiranom predstavom i maskotom Patrolne šape, face-painting, pozivnice, vatromet"
- Igraonica Gnezdo (Instagram, dated, evidence tier A): "BIOSKOP U GNEZDU - TOY STORY 5!" (2026-11-27) and "ČITALAČKA RADIONICA: ZOG - ŠKOLA ZA ZMAJEVE" (2026-11-23)
- Cosmo Kids Big: "Naši animatori vode mališane kroz prave misije zabave, trke, igre i avanture"
- Correct NO (Good Game, an internet gaming café): "EESTEC LC Novi Sad u saradnji sa @good.game.ns organizuje studentski League of Legends turnir"

### Cost

Live spend from the `provider_call` ledger, both runs: **$0.0340**.

| Stage | Provider | Calls | Spend | Share |
|---|---|---|---|---|
| S1 discovery | Apify kaix Maps | 3 runs (36 places) | $0.0046 | 13% |
| S7 qualify | OpenRouter (GLM 5.3 flash, Gemini 3.1 flash-lite fallback, Gemini 3.6 flash escalation) | 19 billed + 14 failed at $0 | $0.0216 | 64% |
| S8 Instagram | Apify instagram-profile-scraper | 2 runs (3 profiles) | $0.0078 | 23% |

- **Cost per place discovered:** $0.00094.
- **Cost per qualified org (= per lead, all tier D):** $0.0028. Per *correct* lead: $0.0031.
- **No named people yet:** cost per tier-A/B/C lead is not measurable.
- **Qualify was overpaid:** 13 of 19 billed calls went to the Gemini fallback (~$0.0013/call). The GLM primary was failing at the time: the provider requires reasoning on. Since the route fix, a GLM call costs ~$0.0005, so expect about $0.0007 per place all-in.

### Projection for the full pilot (when approved)

The pilot is Novi Sad + Beograd × play centres + hotels, at most 250 places per run, so at most 1,000 places.
- **Time:** about 10–25 minutes.
  - S1 is 4 Maps runs of 1–3 minutes each.
  - Processing runs at ~1.5 s per org with 8 parallel crawls.
- **Spend:** about $0.3–1 against the $4 cap.
- **Leads:** about 40 counted (the target).
  - The run stops at the target, likely after ~120–150 released orgs.
  - Expect mostly tier D, with roughly 70% of the emails free-mail.

## Run the pilot (real spend)

```bash
cd /root/BizHack/pipeline && export DATABASE_URL=postgresql://bizhack:bizhack@localhost:54330/bizhack
uv run bizhack db migrate && uv run bizhack db seed-routes --keep-toggles
nohup uv run bizhack worker commands > /tmp/bizhack-worker.log 2>&1 &          # spends on campaign.start
cd ../web && DATA_SOURCE=postgres DATABASE_URL=$DATABASE_URL npm run build \
  && (DATA_SOURCE=postgres DATABASE_URL=$DATABASE_URL nohup npm run start -- -p 3111 > /tmp/bizhack-web.log 2>&1 &)
node scripts/pilot-create.mjs        # wizard: RS, play centres + hotels, Novi Sad + Beograd, 250/run, target 40, $4
                                      # personas owner, head, manager, marketing_pr, sales, program_events, playroom_manager
cd ../pipeline && uv run bizhack campaign status <id>                       # repeat until done / exhausted / budget_blocked
cd ../web && node scripts/pilot-shots.mjs <id> pilot light                  # dashboard, orgs, leads, activity, lead sheet
cd ../pipeline && uv run bizhack campaign export <id> --out ../docs/pilot/rs-playcentres-hotels-leads.csv
kill %1   # stop the worker when finished: an idle worker still runs any campaign started from the console
```

Before the run, check that the Apify account (Free plan) has credit left: S1 needs about $0.13 per 1,000 places, plus $0.0026 per Instagram run. Then QA a sample in the console (**Leads → Needs QA**) before any outreach.

## Changes made in this pass

- **S5 extractor** (`crawl-extract/2`): thin or JS-only pages keep `# <title>` plus the meta / Open Graph description as text. Tests: `test_js_only_page_keeps_title_and_meta_description`, `test_js_only_site_head_text_passes_the_prefilter`.
- **S7 prompt `qualify_v2`**: generic celebrations and venue hire ("svadbe, rođendani, krštenja") don't count unless children or families are named, and a gaming-room "igraonica" is not a kids' activity. It adds a fourth few-shot. Verdicts record `prompt_version`.
- **Console funnel** (Postgres mode): stages now come from row facts.
  - Before: `parked` (released + crawled, no signal) was counted as "not released", and "People found" counted orgs past S9 rather than named people.
  - The live smoke dashboard therefore showed "Released 8, 88% qualified" where the truth was 20 released, 35% qualified.
- **Wizard**: the `manager` (T1 in RS) and `sales` (T2) personas from `personas.yaml` were not selectable in any group. They now are, and both are suggested for hotels and play centres.
- **Scripts**:
  - `web/scripts/pilot-create.mjs` creates and starts a campaign through the UI;
  - `web/scripts/pilot-shots.mjs` takes read-only screenshots;
  - `pipeline/scripts/offline_worker.py` is the fixture-backed worker.
- **Git hygiene**: `.gitignore` excludes `docs/pilot/*.csv`, `web/.screenshots/*.csv` and `*.leads.csv`.

## Known limitations

- **No named decision-makers yet** in live data, so everything is tier D. Tiers C/B need registry representatives (RS APR) or LinkedIn, and A1/B1 also need `--verify-emails` (Reoon).
- **Precision checks**:
  - YES is accepted on undated "evergreen" evidence (evidence tier B), which is fine for play centres, whose birthday parties are an ongoing service.
  - For hotels, PLAN.md's "YES needs dated evidence" rule is not enforced.
  - The QA sampler (5% + escalations, pause below 0.9 precision) is not automated.
- **Coverage**:
  - Orgs with no website and no Maps-listed Instagram end as `no_signal`.
  - There is no headless rendering (Playwright/Jina) for JS sites beyond the head-block fallback.
  - There is no Facebook channel.
- **Data quality**:
  - `org.city` is stored in Cyrillic from Maps ("Нови Сад") next to Latin names.
  - Gaming rooms enter the play-centre universe, because Maps types "Играоница" as `video_arcade`. They are rejected, but cost a crawl.
- **Operations**:
  - One worker process.
  - The console's pause takes effect between stages.
  - Not-found campaign/org pages return HTTP 200 with the not-found UI.
  - The universe estimate in the wizard is a heuristic until S1 runs.
- **Legal**: noted, not engineered (see PLAN.md). In Serbia the laws on unsolicited B2B email conflict. Outreach drafts are never sent automatically.

## Next 5 improvements, ranked by impact on lead yield and quality

1. **Social lookup for orgs with no website.** About half of the missed play centres had neither a website nor a Maps-listed Instagram.
   - Add the S8 SERP step `site:instagram.com "<name>" <city>`, plus Facebook pages via the planned adapters. Accept a match only on link-graph evidence (phone or domain in the bio).
   - Expected: +40–60% qualified play centres, at ~$0.003 per org.
2. **Named decision-makers**, the outreach-quality lever (D → C/B2).
   - The RS APR representative lookup: the owner/director of the legal entity, via the PIB/MB that sites and invoices print.
   - People extraction from IG bios, about pages and email local parts (ime.prezime@) without requiring a title next to the name.
   - Expected: most qualified orgs gain a named T1.
3. **Rendering fallback and dead-domain recovery.**
   - Use Playwright or Jina Reader for pages flagged `render_needed` whose head text is still thin.
   - When the domain is dead, fall back to the Maps-listed or SERP-found social profile.
4. **Maps listing as evidence, plus gaming-room filtering.**
   - Feed name + category (e.g. "Rođendaonica …", "Usluga organizovanja dečjih rođendana") to S6 as a source block. Mark the result as a separate "name-only" QA-required band, so venues with no text still surface for review.
   - Drop `video_arcade`/PS5/esports places before crawl.
   - Recall up, wasted crawls down, at $0.
5. **QA loop and eval gate.**
   - A 150-item labelled RS set (play centres + hotels).
   - Run `qualify_v2` and GLM-vs-Gemini against it, enforce YES precision ≥ 0.9 before promoting a route, and auto-sample 5% of leads plus all escalations into the console's QA queue.
   - Add dated-evidence rules for hotels (seasonal kids' programmes).
   - This is what makes precision claims defensible before outreach at scale.
