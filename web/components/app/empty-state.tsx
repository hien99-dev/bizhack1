import type { LucideIcon } from "lucide-react"
import { Inbox } from "lucide-react"

import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { cn } from "@/lib/utils"

export interface EmptyStateProps {
  icon?: LucideIcon
  title: string
  /** One or two sentences: why it's empty and what to do. */
  description?: React.ReactNode
  /** Primary action (usually a <Button>). */
  action?: React.ReactNode
  secondaryAction?: React.ReactNode
  /** sm = inside cards/tables · default = page-level. */
  size?: "sm" | "default"
  /** Dashed outline (default true). */
  bordered?: boolean
  className?: string
}

export function EmptyState({
  icon: Icon = Inbox,
  title,
  description,
  action,
  secondaryAction,
  size = "default",
  bordered = true,
  className,
}: EmptyStateProps) {
  return (
    <Empty className={cn(bordered && "border", size === "sm" ? "gap-4 p-6 md:p-8" : "min-h-72", className)}>
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <Icon aria-hidden />
        </EmptyMedia>
        <EmptyTitle className={cn(size === "sm" && "text-base")}>{title}</EmptyTitle>
        {description && <EmptyDescription>{description}</EmptyDescription>}
      </EmptyHeader>
      {(action || secondaryAction) && (
        <EmptyContent>
          <div className="flex flex-wrap items-center justify-center gap-2">
            {secondaryAction}
            {action}
          </div>
        </EmptyContent>
      )}
    </Empty>
  )
}
