import type { Metadata } from "next"
import { io } from "next/cache"

import { SectionCard } from "@/components/app/section-card"
import { BudgetsPanel } from "@/components/settings/budgets-panel"
import { getDataSource } from "@/lib/data"
import { formatNumber, formatPercent, formatUsd, isoDateInDisplayTz } from "@/lib/format"

export const metadata: Metadata = { title: "Budgets" }

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]

/** Today's calendar position in the display time zone (the zone the ledger groups days by). */
async function currentMonth() {
  // io() keeps the clock read out of the prerendered shell.
  await io()
  const [y, m, d] = isoDateInDisplayTz(Date.now()).split("-").map(Number)
  return { y, m, d, daysInMonth: new Date(Date.UTC(y, m, 0)).getUTCDate() }
}

export default async function BudgetsSettingsPage() {
  const ds = getDataSource()
  const [overview, settings] = await Promise.all([ds.getSpendOverview({ days: 30 }), ds.getAppSettings()])

  const { y, m, d, daysInMonth } = await currentMonth()
  const dailyRate = overview.month_to_date_usd / Math.max(1, d)
  const projected = dailyRate * daysInMonth
  const next = new Date(Date.UTC(y, m, 1))

  const providers = overview.by_provider.filter((p) => p.n_calls > 0)
  const maxSpend = Math.max(0, ...providers.map((p) => p.spend_usd))

  return (
    <div className="flex flex-col gap-6">
      <BudgetsPanel
        settings={settings}
        month={{
          label: `${MONTHS[m - 1]} ${y}`,
          resetsOn: `${MONTHS[next.getUTCMonth()].slice(0, 3)} 1`,
          daysLeft: daysInMonth - d + 1,
        }}
        mtd={overview.month_to_date_usd}
        projected={projected}
        dailyRate={dailyRate}
        campaigns={overview.by_campaign}
      />

      <SectionCard
        title={`Spend by provider · last ${overview.days} days`}
        description={`${formatUsd(overview.total_usd)} in total. Unit cost is spend per billable call.`}
        contentClassName="px-0"
      >
        {providers.length === 0 ? (
          <p className="px-5 text-sm text-muted-foreground">No provider calls in this period.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-sm">
              <caption className="sr-only">Spend by provider over the last {overview.days} days</caption>
              <thead>
                <tr className="border-b text-xs text-muted-foreground">
                  <th scope="col" className="py-2 pl-5 text-left font-medium">
                    Provider
                  </th>
                  <th scope="col" className="w-[34%] py-2 text-left font-medium">
                    <span className="sr-only">Share of spend</span>
                  </th>
                  <th scope="col" className="py-2 text-right font-medium">
                    Calls
                  </th>
                  <th scope="col" className="py-2 text-right font-medium">
                    Cache hits
                  </th>
                  <th scope="col" className="py-2 text-right font-medium">
                    Unit cost
                  </th>
                  <th scope="col" className="py-2 pr-5 text-right font-medium">
                    Spend
                  </th>
                </tr>
              </thead>
              <tbody className="tabular-nums">
                {providers.map((p) => (
                  <tr key={p.provider} className="border-b last:border-b-0">
                    <th scope="row" className="py-2.5 pl-5 text-left font-medium">
                      <span className="text-mono-sm">{p.provider}</span>
                    </th>
                    <td className="py-2.5 pr-6">
                      {/* Relative bar only; the exact figures are in the Spend column. */}
                      <div aria-hidden className="h-1.5 w-full overflow-hidden rounded-full bg-brand-soft">
                        <div className="h-full rounded-full bg-primary" style={{ width: `${maxSpend > 0 ? (p.spend_usd / maxSpend) * 100 : 0}%` }} />
                      </div>
                    </td>
                    <td className="py-2.5 text-right">{formatNumber(p.n_calls)}</td>
                    <td className="py-2.5 text-right text-muted-foreground">{formatPercent(p.n_calls ? p.n_cache_hits / p.n_calls : 0)}</td>
                    <td className="py-2.5 text-right">{formatUsd(p.unit_cost_usd, { precision: "unit" })}</td>
                    <td className="py-2.5 pr-5 text-right font-medium">{formatUsd(p.spend_usd)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </SectionCard>
    </div>
  )
}
