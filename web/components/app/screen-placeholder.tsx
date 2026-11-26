import { Hammer } from "lucide-react"

import { cn } from "@/lib/utils"

/**
 * Temporary placeholder that lists what a screen will contain. Screen builders replace it.
 */
export function ScreenPlaceholder({ title = "Planned for this screen", items, children, className }: { title?: string; items: string[]; children?: React.ReactNode; className?: string }) {
  return (
    <div className={cn("rounded-xl border border-dashed bg-muted/20 p-5", className)}>
      <div className="flex items-center gap-2 text-sm font-medium">
        <Hammer aria-hidden className="size-4 text-muted-foreground" />
        {title}
      </div>
      <ul className="mt-3 grid gap-1.5 text-sm text-muted-foreground sm:grid-cols-2">
        {items.map((i) => (
          <li key={i} className="flex gap-2">
            <span aria-hidden className="mt-2 size-1 shrink-0 rounded-full bg-muted-foreground/60" />
            {i}
          </li>
        ))}
      </ul>
      {children && <div className="mt-4">{children}</div>}
    </div>
  )
}
