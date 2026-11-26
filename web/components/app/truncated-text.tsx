import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { cn } from "@/lib/utils"

/**
 * Single-line truncation with the full text in a tooltip (and title for long-press / copy).
 * Give the parent a width (table column size, max-w-*, or flex min-w-0).
 */
export function TruncatedText({
  text,
  className,
  lang,
  tooltip = true,
}: {
  text: string
  className?: string
  /** BCP-47 tag for local-language content (sr-Cyrl, el, mk…). */
  lang?: string
  tooltip?: boolean
}) {
  const span = (
    <span lang={lang} className={cn("block min-w-0 truncate", className)} title={tooltip ? undefined : text}>
      {text}
    </span>
  )
  if (!tooltip) return span
  return (
    <Tooltip>
      <TooltipTrigger asChild>{span}</TooltipTrigger>
      <TooltipContent className="max-w-sm" lang={lang}>
        {text}
      </TooltipContent>
    </Tooltip>
  )
}
