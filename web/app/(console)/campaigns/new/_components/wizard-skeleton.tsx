import { Skeleton } from "@/components/ui/skeleton"

/** Matches the wizard's geometry (stepper, step header, card grid, sticky footer, summary panel). */
export function WizardSkeleton() {
  return (
    <div className="@container" aria-hidden>
      <div className="grid items-start gap-6 @4xl:grid-cols-[minmax(0,1fr)_17.5rem] @6xl:grid-cols-[minmax(0,1fr)_19rem]">
        <div className="@container flex min-w-0 flex-col">
          <div className="flex items-center gap-1.5">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="flex flex-1 items-center gap-2 last:flex-none">
                <Skeleton className="size-6 shrink-0 rounded-full" />
                <Skeleton className="hidden h-4 w-16 @3xl:block" />
                {i < 5 && <Skeleton className="h-px flex-1" />}
              </div>
            ))}
          </div>
          <div className="mt-6 flex flex-col gap-2">
            <Skeleton className="h-3 w-20" />
            <Skeleton className="h-6 w-48" />
            <Skeleton className="h-4 w-full max-w-lg" />
          </div>
          <div className="mt-6 grid gap-2.5 @md:grid-cols-2 @3xl:grid-cols-3">
            {Array.from({ length: 9 }).map((_, i) => (
              <Skeleton key={i} className="h-[104px] rounded-lg" />
            ))}
          </div>
          <div className="mt-8 flex items-center justify-between border-t py-3">
            <Skeleton className="h-9 w-20" />
            <Skeleton className="h-9 w-40" />
          </div>
        </div>
        <Skeleton className="hidden h-96 rounded-xl @4xl:block" />
      </div>
    </div>
  )
}
