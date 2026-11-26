#!/usr/bin/env node
/**
 * Generates the console's reference data from the pipeline's source of truth, so the web app can
 * never drift from what the workers use:
 *
 *   lexicons/countries.yaml                      -> lib/seed/generated/countries.json (+ country-details.json)
 *   lexicons/icp_nace.yaml                       -> lib/seed/generated/icps.json
 *   lexicons/personas.yaml                       -> lib/seed/generated/personas.json
 *   lexicons/paths.yaml                          -> lib/seed/generated/paths.json
 *   lexicons/conditions/kids_family_events.yaml  -> lib/seed/generated/lexicon.json
 *   pipeline/src/bizhack/gateway/routes.yaml     -> lib/seed/generated/routes.json
 *   (key lists of all of the above)              -> lib/seed/generated/keys.ts
 *
 * The typed wrappers live next door (lib/countries.ts, lib/seed/*.ts); they add UI-only extras
 * (flags, short labels, time zones) and never restate YAML data.
 *
 * Usage:
 *   npm run gen:seeds            # write the files (also runs before `npm run build`)
 *   npm run gen:seeds -- --check # exit 1 if the checked-in files are stale (CI)
 *
 * Env: BIZHACK_ROOT overrides the repo root (default: the parent of web/).
 */

import { mkdirSync, readFileSync, writeFileSync, existsSync } from "node:fs"
import { dirname, join, relative, resolve } from "node:path"
import { fileURLToPath } from "node:url"

import { parse } from "yaml"

const WEB = resolve(dirname(fileURLToPath(import.meta.url)), "..")
const ROOT = resolve(process.env.BIZHACK_ROOT ?? join(WEB, ".."))
const OUT = join(WEB, "lib", "seed", "generated")
const CHECK = process.argv.includes("--check")

const SOURCES = {
  countries: join(ROOT, "lexicons", "countries.yaml"),
  icps: join(ROOT, "lexicons", "icp_nace.yaml"),
  personas: join(ROOT, "lexicons", "personas.yaml"),
  paths: join(ROOT, "lexicons", "paths.yaml"),
  lexicon: join(ROOT, "lexicons", "conditions", "kids_family_events.yaml"),
  routes: join(ROOT, "pipeline", "src", "bizhack", "gateway", "routes.yaml"),
}

/* -------------------------------------------------------------------------------------------- */
/* Helpers                                                                                       */
/* -------------------------------------------------------------------------------------------- */

function load(key) {
  const file = SOURCES[key]
  if (!existsSync(file)) fail(`missing source ${relative(ROOT, file)}`)
  // maxAliasCount: routes.yaml reuses provider blocks through anchors.
  return parse(readFileSync(file, "utf8"), { maxAliasCount: 1000 })
}

function fail(msg) {
  console.error(`gen-seeds: ${msg}`)
  process.exit(1)
}

function need(cond, msg) {
  if (!cond) fail(msg)
}

const str = (v) => (v === undefined || v === null ? null : String(v).trim())
const list = (v) => (Array.isArray(v) ? v.map((x) => String(x).trim()).filter(Boolean) : [])
const uniq = (xs) => [...new Set(xs)]

/** `${VAR:-default}` placeholders in routes.yaml resolve to their default (or the env value). */
function expandEnv(v) {
  if (typeof v !== "string") return v
  return v.replace(/\$\{([A-Z0-9_]+)(?::-([^}]*))?\}/g, (_, name, def) => process.env[name] ?? def ?? "")
}

function deepExpand(v) {
  if (Array.isArray(v)) return v.map(deepExpand)
  if (v && typeof v === "object") return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, deepExpand(x)]))
  return expandEnv(v)
}

/* -------------------------------------------------------------------------------------------- */
/* Countries                                                                                     */
/* -------------------------------------------------------------------------------------------- */

/**
 * Two files: countries.json (compact, safe for client bundles: identity, languages, scripts, groups,
 * registry names) and country-details.json (registry sources, portals, channel order, Maps terms;
 * server-side use only).
 */
function genCountries() {
  const doc = load("countries")
  need(doc?.countries && typeof doc.countries === "object", "countries.yaml: no `countries` map")
  return Object.entries(doc.countries).map(([code, c]) => {
    need(c.code === code, `countries.yaml: ${code} has code ${c.code}`)
    need(c.name?.en && c.name?.native, `countries.yaml: ${code} needs name.en and name.native`)
    const scripts = list(c.scripts)
    need(scripts.length > 0, `countries.yaml: ${code} has no scripts`)
    return {
      code,
      name: str(c.name.en),
      name_local: str(c.name.native),
      name_alt: list(c.name.native_alt),
      languages: list(c.languages),
      scripts,
      phone_region: str(c.phone_region) ?? code,
      lexicon_groups: list(c.lexicon_groups),
      date_languages: list(c.date_languages),
      persona_pack: str(c.persona_pack) ?? code,
      id_scheme_keys: (c.id_schemes ?? []).map((s) => str(s.scheme)),
      registry_names: (c.registry_sources ?? []).map((r) => str(r.name)),
      freemail_extra: list(c.freemail_extra),
      shared_institutional_domains: list(c.shared_institutional_domains),
      id_schemes: (c.id_schemes ?? []).map((s) => ({ scheme: str(s.scheme), label: str(s.label) })),
      registry_sources: (c.registry_sources ?? []).map((r) => ({
        key: str(r.key),
        name: str(r.name),
        kind: str(r.kind),
        url: str(r.url),
        gives_persons: Boolean(r.gives_persons),
        licence: str(r.licence),
        refresh: str(r.refresh),
        icps: list(r.icps),
      })),
      event_portals: (c.event_portals ?? []).map((p) => ({ name: str(p.name), url: str(p.url), exposes: str(p.exposes) })),
      channel_priority: {
        by_class: c.channel_priority?.by_class ?? {},
        by_icp: c.channel_priority?.by_icp ?? {},
        linkedin: str(c.channel_priority?.linkedin),
      },
      maps_search_terms: c.maps_search_terms ?? {},
      areas: (c.areas ?? []).map((a) => {
        need(a?.key && a?.native && a?.latn, `countries.yaml: ${code} area ${JSON.stringify(a)} needs key, native and latn`)
        return { key: str(a.key), en: str(a.en) ?? str(a.latn), native: str(a.native), latn: str(a.latn), alt: list(a.alt) }
      }),
      notes: str(c.notes),
    }
  })
}

/* -------------------------------------------------------------------------------------------- */
/* ICPs                                                                                          */
/* -------------------------------------------------------------------------------------------- */

function genIcps() {
  const doc = load("icps")
  need(doc?.icps && typeof doc.icps === "object", "icp_nace.yaml: no `icps` map")
  return Object.entries(doc.icps).map(([key, i]) => {
    need(["public", "ngo_club", "private", "mixed"].includes(i.icp_class), `icp_nace.yaml: ${key} has icp_class ${i.icp_class}`)
    const national = {}
    for (const [country, n] of Object.entries(i.national_codes ?? {})) {
      national[country] = { scheme: str(n.scheme), codes: uniq(Object.values(n.versions ?? {}).flatMap(list)) }
    }
    return {
      key,
      label: str(i.label),
      icp_class: i.icp_class,
      nace: list(i.nace),
      osm_tags: list(i.osm_tags),
      dataforseo_categories: list(i.dataforseo_categories),
      overture_categories: list(i.overture_categories),
      name_terms: list(i.name_terms),
      notes: str(i.notes),
      national_codes: national,
    }
  })
}

/* -------------------------------------------------------------------------------------------- */
/* Personas (country -> persona -> titles, pivoted to persona -> country -> titles)               */
/* -------------------------------------------------------------------------------------------- */

function genPersonas() {
  const doc = load("personas")
  need(doc?.countries && typeof doc.countries === "object", "personas.yaml: no `countries` map")
  /** @type {Map<string, {key: string, tiers: Record<string,string>, descriptions: string[], titles: Record<string,string[]>}>} */
  const byKey = new Map()
  const excluded = {}
  for (const [country, pack] of Object.entries(doc.countries)) {
    excluded[country] = list(pack.excluded_titles)
    for (const [key, p] of Object.entries(pack.personas ?? {})) {
      need(["T1", "T2", "T3"].includes(p.tier), `personas.yaml: ${country}.${key} has tier ${p.tier}`)
      const entry = byKey.get(key) ?? { key, tiers: {}, descriptions: [], titles: {} }
      entry.tiers[country] = p.tier
      if (p.description) entry.descriptions.push(str(p.description))
      entry.titles[country] = list(p.titles)
      byKey.set(key, entry)
    }
  }
  const personas = [...byKey.values()].map((e) => {
    // The persona's headline tier is the one most packs use (ties: the best tier).
    const counts = {}
    for (const t of Object.values(e.tiers)) counts[t] = (counts[t] ?? 0) + 1
    const tier = Object.entries(counts).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))[0][0]
    return { key: e.key, tier, tiers: e.tiers, description: e.descriptions[0] ?? null, titles: e.titles }
  })
  return { personas, excluded_titles: excluded }
}

/* -------------------------------------------------------------------------------------------- */
/* Condition lexicon                                                                             */
/* -------------------------------------------------------------------------------------------- */

function genLexicon() {
  const doc = load("lexicon")
  need(doc?.groups && doc?.country_groups, "kids_family_events.yaml: needs groups and country_groups")
  const groups = {}
  for (const [key, g] of Object.entries(doc.groups)) {
    groups[key] = {
      description: str(g.description),
      aud: list(g.aud),
      act: list(g.act),
      strong: list(g.strong),
      neg: list(g.neg),
      weak_only: list(g.weak_only),
    }
  }
  const countryGroups = {}
  for (const [country, gs] of Object.entries(doc.country_groups)) {
    const l = list(gs)
    for (const g of l) need(groups[g], `kids_family_events.yaml: ${country} uses unknown group ${g}`)
    countryGroups[country] = l
  }
  return {
    key: str(doc.key),
    version: Number(doc.version),
    description: str(doc.description),
    window_tokens: Number(doc.window_tokens),
    country_groups: countryGroups,
    groups,
  }
}

/* -------------------------------------------------------------------------------------------- */
/* Page path hints                                                                               */
/* -------------------------------------------------------------------------------------------- */

function genPaths() {
  const doc = load("paths")
  need(doc?.categories, "paths.yaml: no `categories`")
  return {
    version: Number(doc.version),
    description: str(doc.description),
    depth_penalty: Number(doc.depth_penalty),
    recency_weight: Number(doc.recency_weight),
    recency_days: Number(doc.recency_days),
    exclude_extensions: list(doc.exclude_extensions),
    categories: Object.entries(doc.categories).map(([key, c]) => ({
      key,
      kind: str(c.kind) ?? key,
      weight: Number(c.weight),
      description: str(c.description),
      terms: uniq(list(c.terms)),
    })),
  }
}

/* -------------------------------------------------------------------------------------------- */
/* Gateway routes                                                                                */
/* -------------------------------------------------------------------------------------------- */

function reasoningLevel(r) {
  if (!r || typeof r !== "object") return "off"
  if (r.enabled === false) return "off"
  if (typeof r.effort === "string" && ["low", "medium", "high"].includes(r.effort)) return r.effort
  return r.enabled === true ? "medium" : "off"
}

/** Same mapping as pipeline bizhack.db.routes.ADAPTER_PROVIDERS (provider_route.provider). */
const ADAPTER_PROVIDERS = {
  openrouter: "openrouter",
  apify_actor: "apify",
  apify_scraperlink_serp: "apify",
  kaix_maps: "apify",
  apify_instagram_profile: "apify",
  serper: "serper",
  reoon: "reoon",
  linkedin_xray: "internal",
  dataforseo_maps_serp: "dataforseo",
  dataforseo_listings: "dataforseo",
  gosom: "self_hosted",
}

function genRoutes() {
  const doc = deepExpand(load("routes"))
  need(doc?.routes && typeof doc.routes === "object", "routes.yaml: no `routes` map")
  const provider = []
  const model = []
  for (const [capability, purposes] of Object.entries(doc.routes)) {
    for (const [purpose, chain] of Object.entries(purposes ?? {})) {
      need(Array.isArray(chain), `routes.yaml: ${capability}.${purpose} must be a list`)
      chain.forEach((r, rank) => {
        need(typeof r.adapter === "string", `routes.yaml: ${capability}.${purpose}[${rank}] has no adapter`)
        const params = r.params ?? {}
        if (capability === "llm") {
          const { model: modelId, price_in, price_out, max_tokens, reasoning, provider: providerParams, ...rest } = params
          need(typeof modelId === "string" && modelId, `routes.yaml: llm.${purpose}[${rank}] has no model`)
          model.push({
            purpose,
            rank,
            endpoint: r.adapter,
            model_id: modelId,
            provider_params: { ...(providerParams ?? {}), ...rest },
            reasoning: reasoningLevel(reasoning),
            max_tokens: typeof max_tokens === "number" ? max_tokens : null,
            price_in_per_mtok: typeof price_in === "number" ? price_in : null,
            price_out_per_mtok: typeof price_out === "number" ? price_out : null,
            enabled: r.enabled !== false,
            note: str(r.note),
          })
        } else {
          provider.push({
            capability,
            purpose,
            rank,
            provider: ADAPTER_PROVIDERS[r.adapter] ?? r.adapter,
            adapter: r.adapter,
            params,
            enabled: r.enabled !== false,
            note: str(r.note),
          })
        }
      })
    }
  }
  return { provider, model }
}

/* -------------------------------------------------------------------------------------------- */
/* Output                                                                                        */
/* -------------------------------------------------------------------------------------------- */

const HEADER = "Generated by scripts/gen-seeds.mjs from the pipeline YAML. Do not edit; run `npm run gen:seeds`."

function json(data) {
  return `${JSON.stringify({ $comment: HEADER, ...data }, null, 2)}\n`
}

function keysTs({ countries, icps, personas, lexicon, routes }) {
  const arr = (xs) => `[${xs.map((x) => JSON.stringify(x)).join(", ")}] as const`
  return [
    `// ${HEADER}`,
    "",
    "/** Country packs (lexicons/countries.yaml), in file order. */",
    `export const COUNTRY_CODES = ${arr(countries.map((c) => c.code))}`,
    "",
    "/** ICP keys (lexicons/icp_nace.yaml), in file order. */",
    `export const ICP_KEYS = ${arr(icps.map((i) => i.key))}`,
    "",
    "/** Persona keys across every country pack (lexicons/personas.yaml), first appearance order. */",
    `export const PERSONA_KEYS = ${arr(personas.personas.map((p) => p.key))}`,
    "",
    "/** Lexicon group keys (lexicons/conditions/kids_family_events.yaml). */",
    `export const LEXICON_GROUP_KEYS = ${arr(Object.keys(lexicon.groups))}`,
    "",
    "/** LLM task names with a route in routes.yaml. */",
    `export const ROUTED_MODEL_PURPOSES = ${arr(uniq(routes.model.map((r) => r.purpose)))}`,
    "",
  ].join("\n")
}

const countries = genCountries()
const icps = genIcps()
const personas = genPersonas()
const lexicon = genLexicon()
const paths = genPaths()
const routes = genRoutes()

// Cross-file consistency the UI relies on.
const icpKeys = new Set(icps.map((i) => i.key))
for (const c of countries) {
  for (const r of c.registry_sources) for (const k of r.icps) need(icpKeys.has(k), `countries.yaml: ${c.code}.${r.key} lists unknown ICP ${k}`)
  // "seeded" = the pipeline ships a persona pack and every lexicon group the country uses;
  // otherwise the S0 compile drafts them (the UI flags the pack as a draft).
  const hasPersonas = personas.excluded_titles[c.persona_pack] !== undefined
  const hasLexicon = Boolean(lexicon.country_groups[c.code]) && c.lexicon_groups.every((g) => lexicon.groups[g])
  c.pack_seeded = hasPersonas && hasLexicon
  if (!c.pack_seeded) console.warn(`gen-seeds: ${c.code} pack is a draft (personas: ${hasPersonas}, lexicon: ${hasLexicon})`)
}

const COMPACT = ["code", "name", "name_local", "name_alt", "languages", "scripts", "phone_region", "lexicon_groups", "date_languages", "persona_pack", "pack_seeded", "id_scheme_keys", "registry_names", "areas"]
const pick = (o, keys) => Object.fromEntries(keys.map((k) => [k, o[k]]))
const omit = (o, keys) => Object.fromEntries(Object.entries(o).filter(([k]) => !keys.includes(k) || k === "code"))

const files = {
  "countries.json": json({ countries: countries.map((c) => pick(c, COMPACT)) }),
  "country-details.json": json({ countries: countries.map((c) => omit(c, COMPACT)) }),
  "icps.json": json({ icps }),
  "personas.json": json(personas),
  "lexicon.json": json(lexicon),
  "paths.json": json(paths),
  "routes.json": json(routes),
  "keys.ts": keysTs({ countries, icps, personas, lexicon, routes }),
}

mkdirSync(OUT, { recursive: true })
const stale = []
for (const [name, content] of Object.entries(files)) {
  const file = join(OUT, name)
  const current = existsSync(file) ? readFileSync(file, "utf8") : null
  if (current === content) continue
  if (CHECK) stale.push(name)
  else writeFileSync(file, content)
}

if (CHECK) {
  if (stale.length) fail(`stale generated seeds (${stale.join(", ")}): run \`npm run gen:seeds\``)
  console.log("gen-seeds: generated seeds are up to date")
} else {
  console.log(
    `gen-seeds: ${countries.length} countries, ${icps.length} ICPs, ${personas.personas.length} personas, ` +
      `${Object.keys(lexicon.groups).length} lexicon groups, ${paths.categories.length} path categories, ` +
      `${routes.provider.length} provider + ${routes.model.length} model routes -> ${relative(WEB, OUT)}/`,
  )
}
