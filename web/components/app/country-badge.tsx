import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { getCountry } from "@/lib/countries"
import type { CountryCode } from "@/lib/types"
import { cn } from "@/lib/utils"

const SCRIPT_NAMES = { Cyrl: "Cyrillic", Latn: "Latin", Grek: "Greek" } as const

/** Flag + ISO code, with name, local name and languages in a tooltip. */
export function CountryBadge({
  code,
  showName = false,
  tooltip = true,
  className,
}: {
  code: CountryCode
  /** Show the English name after the code. */
  showName?: boolean
  tooltip?: boolean
  className?: string
}) {
  const c = getCountry(code)
  const badge = (
    <span
      data-slot="country-badge"
      className={cn("inline-flex shrink-0 items-center gap-1.5 text-xs font-medium whitespace-nowrap", className)}
      aria-label={showName ? undefined : c.name}
    >
      <span aria-hidden className="text-sm leading-none">
        {c.flag}
      </span>
      <span className="tabular-nums" aria-hidden={showName ? undefined : true}>
        {code}
      </span>
      {showName && <span className="font-normal text-muted-foreground">{c.name}</span>}
    </span>
  )
  if (!tooltip) return badge
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span tabIndex={0} className="inline-flex rounded-sm outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50">
          {badge}
        </span>
      </TooltipTrigger>
      <TooltipContent className="max-w-64">
        <div className="font-medium">
          {c.name} <span className="font-normal opacity-80">· {c.name_local}</span>
        </div>
        <div className="opacity-80">
          {c.languages.map((l) => `${l.name} (${l.scripts.map((s) => SCRIPT_NAMES[s]).join(", ")})`).join(" · ")}
        </div>
      </TooltipContent>
    </Tooltip>
  )
}
