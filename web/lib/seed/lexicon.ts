import data from "@/lib/seed/generated/lexicon.json"
import paths from "@/lib/seed/generated/paths.json"
import type { CountryCode, LexiconTerms } from "@/lib/types"

/**
 * The prefilter lexicon for the kids & family events condition, generated from
 * lexicons/conditions/kids_family_events.yaml, and the page-selection path hints from
 * lexicons/paths.yaml (scripts/gen-seeds.mjs). Server-side only (large term lists).
 */

export const KIDS_FAMILY_LEXICON = {
  key: data.key,
  version: data.version,
  description: data.description,
  window_tokens: data.window_tokens,
} as const

export interface LexiconGroup {
  description: string | null
  terms: LexiconTerms
  /** Terms that can only ever give the "weak" band (universal programmes, demoted facility terms). */
  weak_only: string[]
}

export const LEXICON_GROUPS: Record<string, LexiconGroup> = Object.fromEntries(
  Object.entries(data.groups).map(([key, g]) => [
    key,
    { description: g.description, terms: { aud: g.aud, act: g.act, strong: g.strong, neg: g.neg }, weak_only: g.weak_only },
  ]),
)

/** Lexicon groups the prefilter runs per country (country_groups in the YAML). */
export const COUNTRY_LEXICON_GROUPS = data.country_groups as Record<CountryCode, string[]>

const ROLES = ["aud", "act", "strong", "neg"] as const

/** Terms per role kept in a compiled spec's preview (the full lexicon stays with the pipeline). */
export const LEXICON_PREVIEW_PER_ROLE = 24

/**
 * Preview of the lexicon a country's campaigns use: the groups, up to LEXICON_PREVIEW_PER_ROLE
 * terms per role (round-robin over the groups so every script and language is represented) and
 * the full de-duplicated term count.
 */
export function lexiconPreview(country: CountryCode): { groups: string[]; terms: LexiconTerms; term_count: number } {
  const groups = COUNTRY_LEXICON_GROUPS[country] ?? []
  const terms: LexiconTerms = { aud: [], act: [], strong: [], neg: [] }
  let term_count = 0
  for (const role of ROLES) {
    const lists = groups.map((g) => LEXICON_GROUPS[g]?.terms[role] ?? [])
    const all = new Set(lists.flat())
    term_count += all.size
    const picked: string[] = []
    for (let i = 0; picked.length < Math.min(LEXICON_PREVIEW_PER_ROLE, all.size); i++) {
      let added = false
      for (const l of lists) {
        const t = l[i]
        if (t === undefined) continue
        added = true
        if (!picked.includes(t) && picked.length < LEXICON_PREVIEW_PER_ROLE) picked.push(t)
      }
      if (!added) break
    }
    terms[role] = picked
  }
  return { groups, terms, term_count }
}

/* Page selection (S5) ------------------------------------------------------------------------- */

export interface PathCategory {
  key: string
  kind: string
  weight: number
  description: string | null
  terms: string[]
}

export const PAGE_PATH_HINTS: {
  depth_penalty: number
  recency_weight: number
  recency_days: number
  categories: PathCategory[]
} = {
  depth_penalty: paths.depth_penalty,
  recency_weight: paths.recency_weight,
  recency_days: paths.recency_days,
  categories: paths.categories,
}
