/**
 * Cyrillic / Greek -> Latin transliteration and a match fold for script-insensitive search
 * ("cacak" finds "Чачак", "muzeio" finds "Μουσείο"). Mirrors the spirit of the pipeline's
 * normalise_for_match, not its exact output.
 */

const SR: Record<string, string> = {
  а: "a", б: "b", в: "v", г: "g", д: "d", ђ: "đ", е: "e", ж: "ž", з: "z", и: "i", ј: "j", к: "k",
  л: "l", љ: "lj", м: "m", н: "n", њ: "nj", о: "o", п: "p", р: "r", с: "s", т: "t", ћ: "ć", у: "u",
  ф: "f", х: "h", ц: "c", ч: "č", џ: "dž", ш: "š",
}

const MK: Record<string, string> = {
  ...SR,
  ѓ: "gj", ќ: "kj", ѕ: "dz", џ: "dž", ј: "j", љ: "lj", њ: "nj",
}

const BG: Record<string, string> = {
  а: "a", б: "b", в: "v", г: "g", д: "d", е: "e", ж: "zh", з: "z", и: "i", й: "y", к: "k", л: "l",
  м: "m", н: "n", о: "o", п: "p", р: "r", с: "s", т: "t", у: "u", ф: "f", х: "h", ц: "ts", ч: "ch",
  ш: "sh", щ: "sht", ъ: "a", ь: "y", ю: "yu", я: "ya",
}

const EL: Record<string, string> = {
  α: "a", ά: "a", β: "v", γ: "g", δ: "d", ε: "e", έ: "e", ζ: "z", η: "i", ή: "i", θ: "th", ι: "i",
  ί: "i", ϊ: "i", ΐ: "i", κ: "k", λ: "l", μ: "m", ν: "n", ξ: "x", ο: "o", ό: "o", π: "p", ρ: "r",
  σ: "s", ς: "s", τ: "t", υ: "y", ύ: "y", ϋ: "y", ΰ: "y", φ: "f", χ: "ch", ψ: "ps", ω: "o", ώ: "o",
}

const GREEK_DIGRAPHS: [RegExp, string][] = [
  [/ου/g, "ou"],
  [/ού/g, "ou"],
  [/αι/g, "ai"],
  [/ει/g, "ei"],
  [/οι/g, "oi"],
  [/μπ/g, "b"],
  [/ντ/g, "nt"],
  [/γκ/g, "gk"],
]

export type TranslitLang = "sr" | "mk" | "bg" | "el"

function mapChars(input: string, table: Record<string, string>): string {
  let out = ""
  for (const ch of input) {
    const lower = ch.toLowerCase()
    const mapped = table[lower]
    if (mapped === undefined) {
      out += ch
    } else if (ch !== lower) {
      out += mapped.charAt(0).toUpperCase() + mapped.slice(1)
    } else {
      out += mapped
    }
  }
  return out
}

/** Transliterate to Latin for display (name_latn). Unknown characters pass through. */
export function transliterate(input: string, lang: TranslitLang): string {
  switch (lang) {
    case "sr":
      return mapChars(input, SR)
    case "mk":
      return mapChars(input, MK)
    case "bg":
      return mapChars(input, BG)
    case "el": {
      let s = input
      // Handle common digraphs on a lower-cased copy only where the casing is uniform.
      for (const [re, rep] of GREEK_DIGRAPHS) s = s.replace(re, rep)
      return mapChars(s, EL)
    }
  }
}

export function detectScript(input: string): "Cyrl" | "Latn" | "Grek" | "mixed" | null {
  let cyr = 0
  let lat = 0
  let grk = 0
  for (const ch of input) {
    if (/[Ѐ-ӿ]/.test(ch)) cyr++
    else if (/[Ͱ-Ͽἀ-῿]/.test(ch)) grk++
    else if (/[A-Za-zÀ-ɏ]/.test(ch)) lat++
  }
  const kinds = [cyr > 0, lat > 0, grk > 0].filter(Boolean).length
  if (kinds === 0) return null
  if (kinds > 1) {
    const max = Math.max(cyr, lat, grk)
    // Mostly one script with a few Latin acronyms (e.g. "ТЦ Mall") counts as that script.
    if (max / (cyr + lat + grk) < 0.8) return "mixed"
  }
  if (cyr >= lat && cyr >= grk) return "Cyrl"
  if (grk >= lat) return "Grek"
  return "Latn"
}

/**
 * Fold for matching: transliterate any Cyrillic/Greek, lowercase, strip diacritics, đ -> dj,
 * collapse whitespace. Both sides of a comparison must be folded.
 */
export function foldForMatch(input: string): string {
  let s = input
  if (/[Ͱ-Ͽἀ-῿]/.test(s)) s = transliterate(s, "el")
  if (/[Ѐ-ӿ]/.test(s)) {
    // Bulgarian-only letters pick the BG table; otherwise the SR/MK table covers both.
    s = /[щъьюяй]/i.test(s) ? transliterate(s, "bg") : transliterate(s, "mk")
  }
  s = s.toLowerCase().replace(/đ/g, "dj")
  s = s.normalize("NFD").replace(/[̀-ͯ]/g, "")
  return s.replace(/[^\p{L}\p{N}@.\s-]/gu, " ").replace(/\s+/g, " ").trim()
}

export function matchesQuery(haystack: (string | null | undefined)[], query: string): boolean {
  const q = foldForMatch(query)
  if (!q) return true
  const text = foldForMatch(haystack.filter(Boolean).join(" "))
  return q.split(" ").every((part) => text.includes(part))
}
