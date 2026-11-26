import data from "@/lib/seed/generated/countries.json"
import type { CountryArea, CountryCode, CountryPack, LanguagePack, ScriptCode } from "@/lib/types"

/**
 * The 11 Balkan country packs, generated from lexicons/countries.yaml (scripts/gen-seeds.mjs).
 * Languages and scripts drive lexicon selection, evidence rendering (lang attribute on
 * local-language quotes) and persona title matching. Only UI extras live here: flags, TLDs, the
 * dialling prefix, the display time zone and language display names.
 */

interface CountryExtras {
  flag: string
  tlds: string[]
  phone_prefix: string
  time_zone: string
}

const EXTRAS: Record<CountryCode, CountryExtras> = {
  RS: { flag: "🇷🇸", tlds: [".rs", ".срб"], phone_prefix: "+381", time_zone: "Europe/Belgrade" },
  HR: { flag: "🇭🇷", tlds: [".hr"], phone_prefix: "+385", time_zone: "Europe/Zagreb" },
  BA: { flag: "🇧🇦", tlds: [".ba"], phone_prefix: "+387", time_zone: "Europe/Sarajevo" },
  ME: { flag: "🇲🇪", tlds: [".me"], phone_prefix: "+382", time_zone: "Europe/Podgorica" },
  MK: { flag: "🇲🇰", tlds: [".mk", ".мкд"], phone_prefix: "+389", time_zone: "Europe/Skopje" },
  SI: { flag: "🇸🇮", tlds: [".si"], phone_prefix: "+386", time_zone: "Europe/Ljubljana" },
  AL: { flag: "🇦🇱", tlds: [".al"], phone_prefix: "+355", time_zone: "Europe/Tirane" },
  XK: { flag: "🇽🇰", tlds: [".xk", ".com"], phone_prefix: "+383", time_zone: "Europe/Belgrade" },
  BG: { flag: "🇧🇬", tlds: [".bg", ".бг"], phone_prefix: "+359", time_zone: "Europe/Sofia" },
  GR: { flag: "🇬🇷", tlds: [".gr", ".ελ"], phone_prefix: "+30", time_zone: "Europe/Athens" },
  RO: { flag: "🇷🇴", tlds: [".ro"], phone_prefix: "+40", time_zone: "Europe/Bucharest" },
}

/** Display name and the scripts each language is written in (intersected with the country's). */
const LANGUAGES: Record<string, { name: string; scripts: ScriptCode[] }> = {
  sr: { name: "Serbian", scripts: ["Cyrl", "Latn"] },
  hr: { name: "Croatian", scripts: ["Latn"] },
  bs: { name: "Bosnian", scripts: ["Latn", "Cyrl"] },
  cnr: { name: "Montenegrin", scripts: ["Latn", "Cyrl"] },
  mk: { name: "Macedonian", scripts: ["Cyrl"] },
  sl: { name: "Slovenian", scripts: ["Latn"] },
  sq: { name: "Albanian", scripts: ["Latn"] },
  bg: { name: "Bulgarian", scripts: ["Cyrl"] },
  el: { name: "Greek", scripts: ["Grek"] },
  ro: { name: "Romanian", scripts: ["Latn"] },
  hu: { name: "Hungarian", scripts: ["Latn"] },
  it: { name: "Italian", scripts: ["Latn"] },
  de: { name: "German", scripts: ["Latn"] },
  tr: { name: "Turkish", scripts: ["Latn"] },
  ru: { name: "Russian", scripts: ["Cyrl"] },
  en: { name: "English", scripts: ["Latn"] },
}

/** "APR Open Data API (companies, NGOs, …)" → "APR Open Data API". */
function shortRegistryName(name: string): string {
  const short = name.replace(/\s*\([^)]*\)\s*$/, "").replace(/\s+-\s+.*$/, "").trim()
  return short || name
}

function toPack(c: (typeof data.countries)[number]): CountryPack {
  const code = c.code as CountryCode
  const scripts = c.scripts as ScriptCode[]
  const languages: LanguagePack[] = c.languages.map((l) => {
    const meta = LANGUAGES[l] ?? { name: l, scripts }
    const own = scripts.filter((s) => meta.scripts.includes(s))
    return { code: l, name: meta.name, scripts: own.length ? own : [scripts[0]] }
  })
  return {
    code,
    name: c.name,
    name_local: c.name_local,
    name_alt: c.name_alt,
    ...EXTRAS[code],
    languages,
    scripts,
    primary_script: scripts[0],
    lexicon_groups: c.lexicon_groups,
    persona_pack: c.persona_pack,
    pack_status: c.pack_seeded ? "seeded" : "draft",
    registries: c.registry_names.map(shortRegistryName),
    id_schemes: c.id_scheme_keys,
    areas: c.areas,
  }
}

export const COUNTRIES: CountryPack[] = data.countries.map(toPack)

const BY_CODE = new Map(COUNTRIES.map((c) => [c.code, c]))

export function getCountry(code: CountryCode): CountryPack {
  const c = BY_CODE.get(code)
  if (!c) throw new Error(`Unknown country code: ${code}`)
  return c
}

export function findCountry(code: string | null | undefined): CountryPack | undefined {
  return code ? BY_CODE.get(code as CountryCode) : undefined
}

export function isCountryCode(code: string): code is CountryCode {
  return BY_CODE.has(code as CountryCode)
}

/** Primary BCP-47 tag for local-language content of a country (for `lang` attributes). */
export function countryLang(code: CountryCode, script?: string | null): string {
  const pack = getCountry(code)
  const lang = pack.languages[0]
  if (lang.scripts.length > 1 && script && script !== "mixed") return `${lang.code}-${script}`
  // Greek written in Latin letters (Greeklish) and the like.
  if (script && script !== "mixed" && !lang.scripts.includes(script as ScriptCode)) return `${lang.code}-${script}`
  return lang.code
}

/** S1 discovery areas of a country pack (largest first). */
export function countryAreas(code: CountryCode): CountryArea[] {
  return findCountry(code)?.areas ?? []
}

/** The pack area a stored campaign.areas value refers to (by key or any of its names), if any. */
export function findArea(code: CountryCode, name: string): CountryArea | undefined {
  const fold = (s: string) => s.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().trim()
  const want = fold(name)
  return countryAreas(code).find((a) => a.key === name || [a.latn, a.native, a.en, ...a.alt].some((n) => fold(n) === want))
}

/** Display label of a stored area name: the pack's Latin name, else the name as typed. */
export function areaLabel(code: CountryCode, name: string): string {
  return findArea(code, name)?.latn ?? name
}
