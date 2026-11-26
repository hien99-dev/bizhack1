import data from "@/lib/seed/generated/personas.json"
import type { CountryCode, PersonaDef, PersonaKey, RoleTier } from "@/lib/types"

/**
 * Persona definitions, generated from lexicons/personas.yaml (scripts/gen-seeds.mjs): tier and
 * localised titles for every country pack. UI extras here: the display label and a short
 * description where the YAML has none.
 */
// Partial: a persona added to the YAML shows with a label derived from its key until it gets one here.
const UI: Partial<Record<PersonaKey, { label: string; description?: string }>> = {
  head: { label: "Director / head", description: "Head of the institution or company" },
  owner: { label: "Owner / founder", description: "Private venues and play centres" },
  association_head: { label: "Association chair", description: "Chair of an association or club" },
  secretary: { label: "Association secretary", description: "Statutory contact of an association" },
  deputy_head: { label: "Deputy head" },
  department_head: { label: "Department head" },
  marketing_pr: { label: "Marketing / PR" },
  mall_manager: { label: "Mall manager", description: "Shopping-centre management" },
  program_events: { label: "Programme / events coordinator", description: "Programme and events owners" },
  museum_educator: { label: "Museum educator" },
  children_librarian: { label: "Children's librarian" },
  school_pedagogue: { label: "School pedagogue" },
  playroom_manager: { label: "Play centre manager" },
  staff: { label: "Other staff", description: "Fallback contacts when nobody senior is listed" },
  mayor: { label: "Mayor", description: "Head of the municipality" },
  deputy_mayor: { label: "Deputy mayor", description: "Target by portfolio (children, education, culture, sport)" },
  manager: { label: "Manager", description: "Generic or venue manager" },
  curator: { label: "Curator", description: "Heads many small museums (BG)" },
  chitalishte_chair: { label: "Chitalishte chair", description: "Board chair of a community centre (BG)" },
  librarian: { label: "Librarian", description: "Often the head of a small communal library" },
  sports_head: { label: "Sports head" },
  board_member: { label: "Board member" },
  council_member: { label: "Council member", description: "Non-executive, deprioritised" },
  unit_coordinator: { label: "Unit coordinator", description: "Head of a satellite kindergarten or school unit (RO)" },
  sales: { label: "Sales / bookings", description: "Sales, bookings and group-sales managers (hotels, venues)" },
}

const humanize = (key: string) => key.charAt(0).toUpperCase() + key.slice(1).replaceAll("_", " ")

export const PERSONAS: PersonaDef[] = data.personas.map((p) => {
  const key = p.key as PersonaKey
  const description = UI[key]?.description ?? p.description ?? undefined
  return {
    key,
    label: UI[key]?.label ?? humanize(key),
    tier: p.tier as RoleTier,
    tiers: p.tiers as PersonaDef["tiers"],
    ...(description ? { description } : {}),
    titles: p.titles as PersonaDef["titles"],
  }
})

/** Titles that never make a contact target (animators, liquidators, …), per country pack. */
export const EXCLUDED_TITLES = data.excluded_titles as Partial<Record<CountryCode, string[]>>

const BY_KEY = new Map(PERSONAS.map((p) => [p.key, p]))

export function getPersona(key: PersonaKey): PersonaDef {
  const p = BY_KEY.get(key)
  if (!p) throw new Error(`Unknown persona key: ${key}`)
  return p
}

export function personaLabel(key: PersonaKey | null | undefined): string {
  if (!key) return "—"
  return BY_KEY.get(key)?.label ?? key
}

export function personaTitles(key: PersonaKey, country: CountryCode): string[] {
  return BY_KEY.get(key)?.titles[country] ?? []
}

/** Tier of a persona in one country pack (falls back to its headline tier). */
export function personaTier(key: PersonaKey, country?: CountryCode): RoleTier {
  const p = getPersona(key)
  return (country && p.tiers[country]) || p.tier
}

/** Personas the country pack defines. */
export function personasForCountry(country: CountryCode): PersonaDef[] {
  return PERSONAS.filter((p) => (p.titles[country]?.length ?? 0) > 0)
}

/** Default target personas for a new campaign. */
export const DEFAULT_PERSONAS: PersonaKey[] = ["head", "marketing_pr", "program_events"]
