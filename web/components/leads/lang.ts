import { countryLang } from "@/lib/countries"
import { detectScript } from "@/lib/translit"
import type { CountryCode } from "@/lib/types"

/** BCP-47 tag for a piece of local-language text (script detected from the text itself). */
export function langFor(country: CountryCode, text: string | null | undefined): string {
  return countryLang(country, text ? detectScript(text) : null)
}
