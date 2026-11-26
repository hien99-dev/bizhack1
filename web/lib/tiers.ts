import type { ContactTier } from "@/lib/types"

export interface TierMeta {
  tier: ContactTier
  /** Short label for badges and legends. */
  short: string
  /** One-line definition (tooltips, legends). */
  description: string
  /** Rank: 0 = best. */
  rank: number
  /** Named decision-maker present. */
  named: boolean
  /** B2: free-mail address published by the org — always flagged visually. */
  flagged: boolean
}

export const TIER_META: Record<ContactTier, TierMeta> = {
  A1: {
    tier: "A1",
    short: "Own work email",
    description: "Named decision-maker with their own work email, published by the org",
    rank: 0,
    named: true,
    flagged: false,
  },
  A2: {
    tier: "A2",
    short: "Verified pattern email",
    description: "Named decision-maker with a pattern-derived, verified work email",
    rank: 1,
    named: true,
    flagged: false,
  },
  B1: {
    tier: "B1",
    short: "Role mailbox",
    description: "Named decision-maker plus a verified org role mailbox (info@, ured@)",
    rank: 2,
    named: true,
    flagged: false,
  },
  B2: {
    tier: "B2",
    short: "Free-mail (flagged)",
    description: "Named decision-maker plus an org-published free-mail address (Gmail etc.) — flagged",
    rank: 3,
    named: true,
    flagged: true,
  },
  C: {
    tier: "C",
    short: "Phone / LinkedIn",
    description: "Named decision-maker reachable by phone or LinkedIn only",
    rank: 4,
    named: true,
    flagged: false,
  },
  D: {
    tier: "D",
    short: "Org-level only",
    description: "Org-level contact only, no named decision-maker",
    rank: 5,
    named: false,
    flagged: false,
  },
}

export function compareTiers(a: ContactTier, b: ContactTier): number {
  return TIER_META[a].rank - TIER_META[b].rank
}

export function bestTier(tiers: ContactTier[]): ContactTier | null {
  if (tiers.length === 0) return null
  return [...tiers].sort(compareTiers)[0]
}
