import { AtSign, Database, Globe, Landmark, Map as MapIcon, MapPin, Ticket, Waypoints, type LucideIcon } from "lucide-react"

import type { DiscoverySource } from "@/components/orgs/query"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import type { IcpClass, OrgIdentifier, SocialProfile } from "@/lib/types"
import { cn } from "@/lib/utils"

export const ICP_CLASS_LABEL: Record<IcpClass, string> = { public: "Public institution", ngo_club: "NGO / club", private: "Private business" }

/** Identifier schemes (org_identifier.scheme) → label, provenance and a human description. */
export const IDENTIFIER_META: Record<string, { label: string; source: DiscoverySource; description: string }> = {
  RS_MB: { label: "MB", source: "registry", description: "Serbian company number (APR)" },
  RS_PIB: { label: "PIB", source: "registry", description: "Serbian tax ID" },
  HR_OIB: { label: "OIB", source: "registry", description: "Croatian personal identification number" },
  HR_MBS: { label: "MBS", source: "registry", description: "Croatian court register number (Sudreg)" },
  BA_JIB: { label: "JIB", source: "registry", description: "Bosnian unique ID (tax)" },
  ME_PIB: { label: "PIB", source: "registry", description: "Montenegrin tax ID (CRPS)" },
  MK_EMBS: { label: "ЕМБС", source: "registry", description: "North Macedonian company number (CRRSM)" },
  SI_MATICNA: { label: "Matična", source: "registry", description: "Slovenian registration number (AJPES)" },
  SI_MS: { label: "Matična", source: "registry", description: "Slovenian registration number (AJPES)" },
  AL_NIPT: { label: "NIPT", source: "registry", description: "Albanian taxpayer ID (QKB)" },
  XK_NUI: { label: "NUI", source: "registry", description: "Kosovo unique ID (ARBK)" },
  BG_EIK: { label: "ЕИК", source: "registry", description: "Bulgarian UIC (Commercial Register)" },
  GR_AFM: { label: "ΑΦΜ", source: "registry", description: "Greek tax number (GEMI)" },
  RO_CUI: { label: "CUI", source: "registry", description: "Romanian fiscal code (ONRC)" },
  GMAPS_CID: { label: "Maps CID", source: "maps", description: "Google Maps listing ID" },
  PLACE_ID: { label: "place_id", source: "maps", description: "Google Places ID" },
  DFS_ID: { label: "DataForSEO", source: "maps", description: "DataForSEO business listing" },
  OVERTURE_GERS: { label: "GERS", source: "overture", description: "Overture Maps place ID" },
  OSM: { label: "OSM", source: "osm", description: "OpenStreetMap element" },
  OSM_NODE: { label: "OSM node", source: "osm", description: "OpenStreetMap node" },
  OSM_WAY: { label: "OSM way", source: "osm", description: "OpenStreetMap way" },
  WIKIDATA: { label: "Wikidata", source: "wikidata", description: "Wikidata item" },
  FB_PAGE_ID: { label: "FB page", source: "social", description: "Facebook page ID" },
  IG_USER: { label: "IG user", source: "social", description: "Instagram user" },
  ULAZNICE_ORG: { label: "Ticketing", source: "ticketing", description: "Ticket portal organiser" },
  DOMAIN: { label: "Domain", source: "web", description: "Website domain" },
}

export function identifierMeta(scheme: string) {
  return IDENTIFIER_META[scheme] ?? { label: scheme.replace(/_/g, " "), source: "registry" as DiscoverySource, description: scheme }
}

/** Public URL for an identifier when one exists (maps, OSM, Wikidata). */
export function identifierUrl(id: OrgIdentifier): string | null {
  switch (id.scheme) {
    case "GMAPS_CID":
      return `https://maps.google.com/?cid=${encodeURIComponent(id.value)}`
    case "OSM_NODE":
      return `https://www.openstreetmap.org/node/${encodeURIComponent(id.value)}`
    case "OSM_WAY":
      return `https://www.openstreetmap.org/way/${encodeURIComponent(id.value)}`
    case "WIKIDATA":
      return `https://www.wikidata.org/wiki/${encodeURIComponent(id.value)}`
    default:
      return null
  }
}

export const SOURCE_META: Record<DiscoverySource, { label: string; description: string; icon: LucideIcon }> = {
  registry: { label: "Registry", description: "Official business / NGO / institution register", icon: Landmark },
  maps: { label: "Maps", description: "Maps listing (Google Maps / DataForSEO)", icon: MapPin },
  osm: { label: "OSM", description: "OpenStreetMap", icon: MapIcon },
  overture: { label: "Overture", description: "Overture Maps places", icon: Waypoints },
  wikidata: { label: "Wikidata", description: "Wikidata", icon: Database },
  web: { label: "Web", description: "Own website crawled", icon: Globe },
  social: { label: "Social", description: "Facebook / Instagram profile matched", icon: AtSign },
  ticketing: { label: "Ticketing", description: "Ticket / event portal", icon: Ticket },
}

const SOURCE_ORDER: DiscoverySource[] = ["registry", "maps", "osm", "overture", "wikidata", "web", "social", "ticketing"]

export function deriveSources(identifiers: OrgIdentifier[], opts: { hasOwnDomain?: boolean | null; socials?: Pick<SocialProfile, "platform">[] }): DiscoverySource[] {
  const set = new Set<DiscoverySource>(identifiers.map((i) => identifierMeta(i.scheme).source))
  if (opts.hasOwnDomain) set.add("web")
  if (opts.socials?.some((s) => s.platform === "facebook" || s.platform === "instagram")) set.add("social")
  return SOURCE_ORDER.filter((s) => set.has(s))
}

/** Compact provenance badges (icon + label, never colour alone). */
export function SourceBadges({ sources, className }: { sources: DiscoverySource[]; className?: string }) {
  if (sources.length === 0) return <span className="text-muted-foreground">—</span>
  return (
    <span className={cn("flex min-w-0 flex-wrap items-center gap-1", className)}>
      {sources.map((s) => {
        const meta = SOURCE_META[s]
        const Icon = meta.icon
        return (
          <Tooltip key={s}>
            <TooltipTrigger asChild>
              <span className="inline-flex h-5 items-center gap-1 rounded-sm border bg-background px-1.5 text-[11px] font-medium text-muted-foreground">
                <Icon aria-hidden className="size-3" />
                {meta.label}
              </span>
            </TooltipTrigger>
            <TooltipContent>{meta.description}</TooltipContent>
          </Tooltip>
        )
      })}
    </span>
  )
}
