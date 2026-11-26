import { TruncatedText } from "@/components/app/truncated-text"
import { countryLang } from "@/lib/countries"
import type { CountryCode, OrgScript } from "@/lib/types"
import { cn } from "@/lib/utils"

/**
 * Org (or person) name in its original script with the Latin transliteration as a quieter second
 * line. Sets `lang` so screen readers and font shaping use the right language.
 */
export function OrgName({
  name,
  latn,
  country,
  script,
  layout = "stacked",
  truncate = true,
  className,
}: {
  name: string
  latn?: string | null
  country?: CountryCode
  script?: OrgScript | null
  /** stacked = two lines · inline = "orig · latn" on one line. */
  layout?: "stacked" | "inline"
  truncate?: boolean
  className?: string
}) {
  const lang = country ? countryLang(country, script) : undefined
  const showLatn = Boolean(latn && latn !== name)
  if (layout === "inline") {
    return (
      <span className={cn("inline-flex min-w-0 items-baseline gap-1.5", className)}>
        <span lang={lang} className={cn("font-medium", truncate && "truncate")}>
          {name}
        </span>
        {showLatn && <span className={cn("text-xs text-muted-foreground", truncate && "truncate")}>{latn}</span>}
      </span>
    )
  }
  return (
    <span className={cn("flex min-w-0 flex-col", className)}>
      {truncate ? <TruncatedText text={name} lang={lang} className="font-medium" /> : <span lang={lang} className="font-medium">{name}</span>}
      {showLatn &&
        (truncate ? (
          <TruncatedText text={latn!} className="text-xs text-muted-foreground" tooltip={false} />
        ) : (
          <span className="text-xs text-muted-foreground">{latn}</span>
        ))}
    </span>
  )
}
