"use client"

import { Monitor, Moon, Sun } from "lucide-react"
import { useTheme } from "next-themes"
import { useSyncExternalStore } from "react"

import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { cn } from "@/lib/utils"

const OPTIONS = [
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
  { value: "system", label: "System", icon: Monitor },
] as const

const subscribe = () => () => {}

/** Theme picker with small previews. Applies instantly and is stored on this device only. */
export function AppearanceCard() {
  const { theme, setTheme } = useTheme()
  // next-themes only knows the stored theme after hydration.
  const mounted = useSyncExternalStore(subscribe, () => true, () => false)
  const value = mounted ? (theme ?? "system") : undefined

  return (
    <section aria-labelledby="appearance-title" className="flex flex-col gap-4 rounded-xl border bg-card p-5">
      <div className="flex flex-col gap-0.5">
        <h2 id="appearance-title" className="text-section-title">
          Appearance
        </h2>
        <p className="text-sm text-muted-foreground">Applies right away and is saved in this browser.</p>
      </div>
      <RadioGroup value={value ?? ""} onValueChange={setTheme} aria-labelledby="appearance-title" className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {OPTIONS.map(({ value: v, label, icon: Icon }) => (
          <label
            key={v}
            className={cn(
              "group flex cursor-pointer flex-col gap-3 rounded-lg border p-3 transition-colors hover:bg-accent/40",
              "has-[[data-state=checked]]:border-primary has-[[data-state=checked]]:bg-brand-soft/40",
              "has-[:focus-visible]:ring-[3px] has-[:focus-visible]:ring-ring/50",
            )}
          >
            <ThemePreview kind={v} />
            <span className="flex items-center gap-2 text-sm font-medium">
              <RadioGroupItem value={v} />
              <Icon aria-hidden className="size-4 text-muted-foreground" />
              {label}
            </span>
          </label>
        ))}
      </RadioGroup>
    </section>
  )
}

/** Miniature console: sidebar + header + two rows, in fixed light / dark colours. */
function ThemePreview({ kind }: { kind: "light" | "dark" | "system" }) {
  if (kind === "system") {
    return (
      <div aria-hidden className="relative h-20 overflow-hidden rounded-md border">
        <div className="absolute inset-0 [clip-path:polygon(0_0,100%_0,0_100%)]">
          <Mini dark={false} />
        </div>
        <div className="absolute inset-0 [clip-path:polygon(100%_0,100%_100%,0_100%)]">
          <Mini dark />
        </div>
      </div>
    )
  }
  return (
    <div aria-hidden className="h-20 overflow-hidden rounded-md border">
      <Mini dark={kind === "dark"} />
    </div>
  )
}

function Mini({ dark }: { dark: boolean }) {
  return (
    <div className={cn("flex h-full w-full", dark ? "bg-[#171717]" : "bg-white")}>
      <div className={cn("flex w-1/4 flex-col gap-1.5 p-2", dark ? "bg-[#1f1f1f]" : "bg-[#f7f7f7]")}>
        <div className="h-2 w-3/4 rounded-sm bg-[#5b4fe0]" />
        <div className={cn("h-1.5 w-full rounded-sm", dark ? "bg-white/15" : "bg-black/10")} />
        <div className={cn("h-1.5 w-2/3 rounded-sm", dark ? "bg-white/15" : "bg-black/10")} />
      </div>
      <div className="flex flex-1 flex-col gap-1.5 p-2">
        <div className={cn("h-2 w-1/2 rounded-sm", dark ? "bg-white/25" : "bg-black/20")} />
        <div className={cn("h-6 rounded-sm border", dark ? "border-white/10 bg-white/5" : "border-black/10 bg-black/[0.02]")} />
        <div className={cn("h-1.5 w-3/4 rounded-sm", dark ? "bg-white/15" : "bg-black/10")} />
      </div>
    </div>
  )
}
