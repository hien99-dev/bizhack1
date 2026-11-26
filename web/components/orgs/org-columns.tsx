"use client"

import type { ColumnDef, SortingState, VisibilityState } from "@tanstack/react-table"
import Link from "next/link"

import { SOCIAL_ICON, SOCIAL_LABEL } from "@/components/app/brand-icons"
import { CountryBadge } from "@/components/app/country-badge"
import { DataTableColumnHeader } from "@/components/app/data-table"
import { Money, Percent } from "@/components/app/format"
import { Mono } from "@/components/app/mono"
import { RelativeTime } from "@/components/app/relative-time"
import { StatusBadge } from "@/components/app/status-badge"
import { TierBadge } from "@/components/app/tier-badge"
import { TruncatedText } from "@/components/app/truncated-text"
import type { OrgListItem } from "@/components/orgs/query"
import { ICP_CLASS_LABEL, SourceBadges } from "@/components/orgs/sources"
import { countryLang } from "@/lib/countries"
import { formatNumber } from "@/lib/format"
import { icpLabel } from "@/lib/seed/icps"
import type { OrgSort } from "@/lib/types"

export const ORG_COLUMN_IDS = ["name", "country", "type", "city", "website", "socials", "verdict", "status", "leads", "sources", "p_qual", "cost", "updated"] as const
export type OrgColumnId = (typeof ORG_COLUMN_IDS)[number]

export const ORG_COLUMN_LABEL: Record<OrgColumnId, string> = {
  name: "Organization",
  country: "Country",
  type: "Type",
  city: "City",
  website: "Website",
  socials: "Socials",
  verdict: "Last verdict",
  status: "Pipeline status",
  leads: "Leads",
  sources: "Sources",
  p_qual: "p(qualified)",
  cost: "Cost",
  updated: "Updated",
}

export const DEFAULT_ORG_COLUMN_VISIBILITY: VisibilityState = { p_qual: false, cost: false }

const SORT_FIELD: Partial<Record<OrgColumnId, OrgSort["field"]>> = {
  name: "name",
  country: "country",
  status: "status",
  verdict: "confidence",
  p_qual: "p_qual",
  cost: "cost_usd",
  updated: "updated_at",
}

export function orgSortToSorting(sort: OrgSort): SortingState {
  const col = (Object.entries(SORT_FIELD) as [OrgColumnId, OrgSort["field"]][]).find(([, f]) => f === sort.field)?.[0]
  return col ? [{ id: col, desc: sort.dir === "desc" }] : []
}

export function orgSortingToSort(sorting: SortingState): OrgSort | null {
  const s = sorting[0]
  const field = s ? SORT_FIELD[s.id as OrgColumnId] : undefined
  return field ? { field, dir: s.desc ? "desc" : "asc" } : null
}

export function orgHref(row: Pick<OrgListItem, "id">, campaignId?: string | null): string {
  return `/organizations/${row.id}${campaignId ? `?campaign=${campaignId}` : ""}`
}

export function orgColumns({ campaignId }: { campaignId?: string | null }): ColumnDef<OrgListItem, unknown>[] {
  return [
    {
      id: "name",
      accessorFn: (r) => r.name_latn ?? r.name_orig,
      size: 260,
      enableHiding: false,
      header: ({ column }) => <DataTableColumnHeader column={column} title="Organization" />,
      cell: ({ row }) => {
        const r = row.original
        const lang = countryLang(r.country, r.script)
        return (
          <div className="flex min-w-0 flex-col gap-0.5">
            <Link
              href={orgHref(r, campaignId)}
              className="block min-w-0 rounded-sm font-medium outline-none hover:underline focus-visible:ring-[3px] focus-visible:ring-ring/50"
            >
              <TruncatedText text={r.name_orig} lang={lang} tooltip={false} />
            </Link>
            {r.name_latn && r.name_latn !== r.name_orig && <TruncatedText text={r.name_latn} className="text-xs text-muted-foreground" tooltip={false} />}
          </div>
        )
      },
    },
    {
      id: "country",
      accessorFn: (r) => r.country,
      size: 84,
      header: ({ column }) => <DataTableColumnHeader column={column} title="Country" />,
      cell: ({ row }) => <CountryBadge code={row.original.country} />,
    },
    {
      id: "type",
      size: 156,
      header: "Type",
      cell: ({ row }) => (
        <div className="flex min-w-0 flex-col gap-0.5">
          <TruncatedText text={row.original.icp_types.map(icpLabel).join(", ") || "—"} className="text-sm" tooltip={false} />
          {row.original.icp_class && <span className="truncate text-xs text-muted-foreground">{ICP_CLASS_LABEL[row.original.icp_class]}</span>}
        </div>
      ),
    },
    {
      id: "city",
      size: 128,
      header: "City",
      cell: ({ row }) =>
        row.original.city ? (
          <TruncatedText text={row.original.city} lang={countryLang(row.original.country, row.original.script)} className="text-sm" tooltip={false} />
        ) : (
          <span className="text-muted-foreground">—</span>
        ),
    },
    {
      id: "website",
      size: 176,
      header: "Website",
      cell: ({ row }) => {
        const r = row.original
        if (!r.website_domain) return <span className="text-sm text-muted-foreground">No website</span>
        if (!r.has_own_domain)
          return (
            <span className="text-sm text-muted-foreground" title={r.website_url ?? undefined}>
              {r.website_domain.includes("facebook") ? "Facebook page only" : r.website_domain}
            </span>
          )
        return (
          <a
            href={r.website_url ?? `https://${r.website_domain}/`}
            target="_blank"
            rel="noopener noreferrer nofollow"
            className="block min-w-0 rounded-sm text-brand outline-none hover:underline focus-visible:ring-[3px] focus-visible:ring-ring/50"
          >
            <Mono truncate>{r.website_domain}</Mono>
            <span className="sr-only">(opens in a new tab)</span>
          </a>
        )
      },
    },
    {
      id: "socials",
      size: 92,
      header: "Socials",
      cell: ({ row }) =>
        row.original.socials.length === 0 ? (
          <span className="text-muted-foreground">
            <span aria-hidden>—</span>
            <span className="sr-only">None found</span>
          </span>
        ) : (
          <span className="flex items-center gap-0.5">
            {row.original.socials.map((s) => {
              const Icon = SOCIAL_ICON[s.platform]
              return (
                <a
                  key={`${s.platform}-${s.handle}`}
                  href={s.url ?? "#"}
                  target="_blank"
                  rel="noopener noreferrer nofollow"
                  title={`${SOCIAL_LABEL[s.platform]} · @${s.handle}`}
                  className="inline-flex size-7 items-center justify-center rounded-md text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50"
                >
                  <Icon className="size-4" />
                  <span className="sr-only">
                    {SOCIAL_LABEL[s.platform]} @{s.handle} (opens in a new tab)
                  </span>
                </a>
              )
            })}
          </span>
        ),
    },
    {
      id: "verdict",
      accessorFn: (r) => r.campaign_org?.confidence ?? -1,
      size: 148,
      sortDescFirst: true,
      header: ({ column }) => <DataTableColumnHeader column={column} title="Last verdict" />,
      cell: ({ row }) => {
        const co = row.original.campaign_org
        if (!co?.verdict) return <span className="text-sm text-muted-foreground">{co ? "Not qualified yet" : "—"}</span>
        return (
          <span className="flex items-center gap-2">
            <StatusBadge kind="verdict" status={co.verdict} size="sm" />
            {co.confidence !== null && <Percent value={co.confidence} className="text-xs text-muted-foreground" />}
          </span>
        )
      },
    },
    {
      id: "status",
      accessorFn: (r) => r.campaign_org?.status ?? "",
      size: 168,
      header: ({ column }) => <DataTableColumnHeader column={column} title="Pipeline status" />,
      cell: ({ row }) => {
        const co = row.original.campaign_org
        if (!co) return <span className="text-sm text-muted-foreground">Not in a campaign</span>
        return (
          <div className="flex min-w-0 flex-col gap-0.5">
            <StatusBadge kind="org" status={co.status} variant="plain" />
            <TruncatedText
              text={row.original.n_campaigns > 1 ? `${co.campaign_name} +${row.original.n_campaigns - 1}` : co.campaign_name}
              className="text-xs text-muted-foreground"
              tooltip={false}
            />
          </div>
        )
      },
    },
    {
      id: "leads",
      size: 88,
      header: "Leads",
      cell: ({ row }) =>
        row.original.n_leads > 0 ? (
          <span className="flex items-center gap-1.5">
            {row.original.best_tier && <TierBadge tier={row.original.best_tier} size="sm" />}
            <span className="text-sm tabular-nums">{formatNumber(row.original.n_leads)}</span>
          </span>
        ) : (
          <span className="text-muted-foreground">
            <span aria-hidden>—</span>
            <span className="sr-only">No leads</span>
          </span>
        ),
    },
    {
      id: "sources",
      size: 184,
      header: "Sources",
      cell: ({ row }) => <SourceBadges sources={row.original.sources} />,
    },
    {
      id: "p_qual",
      accessorFn: (r) => r.campaign_org?.p_qual ?? -1,
      size: 116,
      sortDescFirst: true,
      meta: { align: "right" },
      header: ({ column }) => <DataTableColumnHeader column={column} title="p(qualified)" align="right" />,
      cell: ({ row }) => <Percent value={row.original.campaign_org?.p_qual} />,
    },
    {
      id: "cost",
      accessorFn: (r) => r.campaign_org?.cost_usd ?? 0,
      size: 96,
      sortDescFirst: true,
      meta: { align: "right" },
      header: ({ column }) => <DataTableColumnHeader column={column} title="Cost" align="right" />,
      cell: ({ row }) => <Money value={row.original.campaign_org?.cost_usd} precision="unit" />,
    },
    {
      id: "updated",
      accessorFn: (r) => r.updated_at,
      size: 104,
      sortDescFirst: true,
      header: ({ column }) => <DataTableColumnHeader column={column} title="Updated" />,
      cell: ({ row }) => <RelativeTime date={row.original.updated_at} className="text-sm text-muted-foreground" />,
    },
  ]
}
