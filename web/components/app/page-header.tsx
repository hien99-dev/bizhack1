import Link from "next/link"
import { Fragment } from "react"

import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"

export interface BreadcrumbEntry {
  label: string
  /** Omit for the current page. */
  href?: string
}

export interface PageHeaderProps {
  title: React.ReactNode
  description?: React.ReactNode
  /** Primary action(s), right-aligned. Put the primary button last. */
  actions?: React.ReactNode
  /** Shown above the title for nested pages. The last entry is the current page. */
  breadcrumbs?: BreadcrumbEntry[]
  /** Badges / metadata row under the title (status, country, owner…). */
  meta?: React.ReactNode
  className?: string
}

/** Page title block: breadcrumbs → title + actions → description → meta. */
export function PageHeader({ title, description, actions, breadcrumbs, meta, className }: PageHeaderProps) {
  return (
    <header data-slot="page-header" className={cn("flex flex-col gap-3", className)}>
      {breadcrumbs && breadcrumbs.length > 0 && (
        <Breadcrumb>
          <BreadcrumbList>
            {breadcrumbs.map((b, i) => (
              <Fragment key={`${b.label}-${i}`}>
                {i > 0 && <BreadcrumbSeparator />}
                <BreadcrumbItem className="min-w-0">
                  {b.href && i < breadcrumbs.length - 1 ? (
                    <BreadcrumbLink asChild>
                      <Link href={b.href} className="truncate">
                        {b.label}
                      </Link>
                    </BreadcrumbLink>
                  ) : (
                    <BreadcrumbPage className="max-w-[40ch] truncate">{b.label}</BreadcrumbPage>
                  )}
                </BreadcrumbItem>
              </Fragment>
            ))}
          </BreadcrumbList>
        </Breadcrumb>
      )}
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <h1 className="text-page-title text-balance break-words">{title}</h1>
          {description && <p className="max-w-3xl text-sm text-pretty text-muted-foreground">{description}</p>}
        </div>
        {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {meta && <div className="flex flex-wrap items-center gap-x-3 gap-y-2 text-sm text-muted-foreground">{meta}</div>}
    </header>
  )
}

export function PageHeaderSkeleton({ withBreadcrumbs, withActions = true }: { withBreadcrumbs?: boolean; withActions?: boolean }) {
  return (
    <div className="flex flex-col gap-3" aria-hidden>
      {withBreadcrumbs && <Skeleton className="h-4 w-48" />}
      <div className="flex items-start justify-between gap-6">
        <div className="flex flex-1 flex-col gap-2">
          <Skeleton className="h-7 w-64" />
          <Skeleton className="h-4 w-96 max-w-full" />
        </div>
        {withActions && <Skeleton className="h-9 w-32" />}
      </div>
    </div>
  )
}

/** Standard page padding, max width and vertical rhythm. Wrap every page in it. */
export function PageContainer({
  children,
  className,
  width = "default",
}: {
  children: React.ReactNode
  className?: string
  /** default = 1400px · narrow = 960px (forms, wizards) · full = no max width */
  width?: "default" | "narrow" | "full"
}) {
  return (
    <div
      data-slot="page-container"
      className={cn(
        "mx-auto flex w-full flex-col gap-6 px-4 py-6 md:px-6 lg:px-8",
        width === "default" && "max-w-[1400px]",
        width === "narrow" && "max-w-[960px]",
        className,
      )}
    >
      {children}
    </div>
  )
}

/** A titled section inside a page (no card chrome). */
export function PageSection({
  title,
  description,
  actions,
  children,
  className,
}: {
  title?: React.ReactNode
  description?: React.ReactNode
  actions?: React.ReactNode
  children: React.ReactNode
  className?: string
}) {
  return (
    <section className={cn("flex flex-col gap-3", className)}>
      {(title || actions) && (
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div className="flex flex-col gap-0.5">
            {title && <h2 className="text-section-title">{title}</h2>}
            {description && <p className="text-sm text-muted-foreground">{description}</p>}
          </div>
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  )
}
