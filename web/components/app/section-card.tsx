import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { cn } from "@/lib/utils"

/** Card with a consistent header (title, description, actions) — the default container for panels. */
export function SectionCard({
  title,
  description,
  actions,
  children,
  className,
  contentClassName,
}: {
  title?: React.ReactNode
  description?: React.ReactNode
  actions?: React.ReactNode
  children: React.ReactNode
  className?: string
  /** e.g. "p-0" for edge-to-edge tables. */
  contentClassName?: string
}) {
  return (
    <Card className={cn("gap-4 py-5", className)}>
      {(title || description || actions) && (
        <CardHeader className="px-5">
          {title && <CardTitle className="text-section-title">{title}</CardTitle>}
          {description && <CardDescription>{description}</CardDescription>}
          {actions && <CardAction className="flex items-center gap-2">{actions}</CardAction>}
        </CardHeader>
      )}
      <CardContent className={cn("px-5", contentClassName)}>{children}</CardContent>
    </Card>
  )
}
