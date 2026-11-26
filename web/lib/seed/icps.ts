import data from "@/lib/seed/generated/icps.json"
import type { CountryCode, IcpClass, IcpDef, IcpKey } from "@/lib/types"

/**
 * ICP definitions, generated from lexicons/icp_nace.yaml (scripts/gen-seeds.mjs). The only UI
 * extra is the short label used in chips, filters and table cells.
 */
// Partial: an ICP added to the YAML falls back to its YAML label until it gets a short one here.
const SHORT_LABEL: Partial<Record<IcpKey, string>> = {
  kindergarten: "Kindergartens",
  primary_school: "Primary schools",
  secondary_school: "Secondary schools",
  library: "Libraries",
  museum: "Museums & galleries",
  cultural_centre: "Cultural centres",
  sports_facility: "Sports facilities",
  sports_club: "Sports clubs",
  amusement_park: "Amusement parks",
  play_centre: "Play centres",
  hotel: "Hotels & resorts",
  restaurant: "Restaurants",
  shopping_mall: "Shopping malls",
  municipality: "Municipalities",
  ngo_association: "NGOs & associations",
  childrens_centre: "Children's centres",
}

export const ICPS: IcpDef[] = data.icps.map((i) => {
  const key = i.key as IcpKey
  return {
    key,
    label: i.label,
    short_label: SHORT_LABEL[key] ?? i.label.replace(/\s*\(.*\)$/, ""),
    icp_class: i.icp_class as IcpClass | "mixed",
    nace: i.nace,
    osm_tags: i.osm_tags,
    dataforseo_categories: i.dataforseo_categories,
    overture_categories: i.overture_categories,
    name_terms: i.name_terms,
    ...(i.notes ? { notes: i.notes } : {}),
    national_codes: i.national_codes as IcpDef["national_codes"],
  }
})

const BY_KEY = new Map(ICPS.map((i) => [i.key, i]))

export function getIcp(key: IcpKey): IcpDef {
  const icp = BY_KEY.get(key)
  if (!icp) throw new Error(`Unknown ICP key: ${key}`)
  return icp
}

export function icpLabel(key: IcpKey): string {
  return BY_KEY.get(key)?.short_label ?? key
}

/** NACE codes plus the national activity codes the country uses for this ICP. */
export function icpActivityCodes(key: IcpKey, country: CountryCode): string[] {
  const icp = getIcp(key)
  const national = icp.national_codes?.[country]
  return national ? [...icp.nace, ...national.codes.map((c) => `${national.scheme} ${c}`)] : icp.nace
}
