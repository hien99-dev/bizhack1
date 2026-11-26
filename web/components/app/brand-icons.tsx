import { AtSign, Globe, Mail, Phone, Ticket, Landmark, type LucideIcon } from "lucide-react"

import type { ContactChannel, EvidenceChannel, SocialPlatform } from "@/lib/types"
import { cn } from "@/lib/utils"

/** Simple monochrome brand glyphs (lucide no longer ships brand icons). */
type IconProps = React.SVGProps<SVGSVGElement>

export function FacebookIcon({ className, ...props }: IconProps) {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden className={cn("size-4", className)} {...props}>
      <path d="M13.5 21v-7.5h2.5l.4-3h-2.9V8.6c0-.9.3-1.5 1.5-1.5h1.5V4.4c-.3 0-1.2-.1-2.2-.1-2.2 0-3.7 1.3-3.7 3.8v2.4H8v3h2.6V21h2.9Z" />
    </svg>
  )
}

export function InstagramIcon({ className, ...props }: IconProps) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden className={cn("size-4", className)} {...props}>
      <rect x="3" y="3" width="18" height="18" rx="5" />
      <circle cx="12" cy="12" r="4" />
      <circle cx="17.5" cy="6.5" r="0.6" fill="currentColor" />
    </svg>
  )
}

export function LinkedInIcon({ className, ...props }: IconProps) {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden className={cn("size-4", className)} {...props}>
      <path d="M6.9 8.8H3.8V20h3.1V8.8ZM5.4 4a1.8 1.8 0 1 0 0 3.6 1.8 1.8 0 0 0 0-3.6ZM20.2 13.6c0-3-1.6-4.9-4.3-4.9-1.4 0-2.4.8-2.8 1.5V8.8h-3V20h3.1v-5.6c0-1.5.3-2.9 2.1-2.9 1.8 0 1.8 1.7 1.8 3V20h3.1v-6.4Z" />
    </svg>
  )
}

type AnyIcon = LucideIcon | ((p: IconProps) => React.JSX.Element)

export const SOCIAL_ICON: Record<SocialPlatform, AnyIcon> = {
  facebook: FacebookIcon,
  instagram: InstagramIcon,
  linkedin: LinkedInIcon,
  tiktok: AtSign,
  youtube: AtSign,
  x: AtSign,
}

export const SOCIAL_LABEL: Record<SocialPlatform, string> = {
  facebook: "Facebook",
  instagram: "Instagram",
  linkedin: "LinkedIn",
  tiktok: "TikTok",
  youtube: "YouTube",
  x: "X",
}

export const EVIDENCE_CHANNEL_META: Record<EvidenceChannel, { label: string; icon: AnyIcon }> = {
  web: { label: "Website", icon: Globe },
  fb: { label: "Facebook", icon: FacebookIcon },
  ig: { label: "Instagram", icon: InstagramIcon },
  event: { label: "Event listing", icon: Ticket },
  registry: { label: "Registry", icon: Landmark },
}

export const CONTACT_CHANNEL_META: Record<ContactChannel, { label: string; icon: AnyIcon }> = {
  email: { label: "Email", icon: Mail },
  phone: { label: "Phone", icon: Phone },
  form: { label: "Contact form", icon: Globe },
  fb_inbox: { label: "Facebook inbox", icon: FacebookIcon },
  ig_dm: { label: "Instagram DM", icon: InstagramIcon },
  linkedin: { label: "LinkedIn", icon: LinkedInIcon },
}
