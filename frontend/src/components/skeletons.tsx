/* Loading placeholders shaped like the content they stand in for (no "Načítám…" text). */
import { Skeleton } from '@/components/ui/skeleton'

/** While the session is checked: the shape of the login card. */
export function LoginSkeleton() {
  return (
    <main className="flex min-h-screen items-center justify-center p-4" aria-busy="true" aria-label="Načítání">
      <div className="w-full max-w-sm space-y-4 rounded-[12px] border border-border bg-card p-6">
        <div className="flex items-center gap-2">
          <Skeleton className="size-8 rounded-lg" />
          <Skeleton className="h-5 w-32" />
        </div>
        <Skeleton className="h-8 w-40" />
        <Skeleton className="h-10 w-full" />
        <div className="space-y-1.5">
          <Skeleton className="h-4 w-14" />
          <Skeleton className="h-10 w-full" />
        </div>
        <div className="space-y-1.5">
          <Skeleton className="h-4 w-12" />
          <Skeleton className="h-10 w-full" />
        </div>
        <Skeleton className="h-10 w-full" />
      </div>
    </main>
  )
}

/** The overview: four KPI cards and the worklist. */
export function OverviewSkeleton() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Načítání přehledu">
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="space-y-3 rounded-xl bg-card p-4 ring-1 ring-border">
            <Skeleton className="h-4 w-24" />
            <Skeleton className="h-8 w-32" />
            <Skeleton className="h-3 w-40" />
          </div>
        ))}
      </div>
      <PanelSkeleton rows={4} />
    </div>
  )
}

/** A panel with a heading and a few rows. */
export function PanelSkeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div className="space-y-4 rounded-xl bg-card p-4 ring-1 ring-border sm:p-6">
      <Skeleton className="h-6 w-40" />
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="flex items-center justify-between gap-4">
          <div className="flex-1 space-y-2">
            <Skeleton className="h-4 w-3/5" />
            <Skeleton className="h-3 w-2/5" />
          </div>
          <Skeleton className="h-6 w-20" />
        </div>
      ))}
    </div>
  )
}

/** A detail page: title, then panels. */
export function PageSkeleton({ panels = 2 }: { panels?: number }) {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Načítání">
      <div className="space-y-2">
        <Skeleton className="h-8 w-56" />
        <Skeleton className="h-4 w-72 max-w-full" />
      </div>
      {Array.from({ length: panels }, (_, i) => (
        <PanelSkeleton key={i} />
      ))}
    </div>
  )
}

/** The tenant portal: greeting, the amount to pay, the tabs. */
export function PortalSkeleton() {
  return (
    <div className="space-y-4" aria-busy="true" aria-label="Načítání">
      <div className="space-y-2">
        <Skeleton className="h-4 w-32" />
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-4 w-64 max-w-full" />
      </div>
      <div className="space-y-4 rounded-xl bg-card p-4 ring-1 ring-border sm:p-6">
        <Skeleton className="h-4 w-48" />
        <Skeleton className="h-10 w-40" />
        <div className="grid gap-4 sm:grid-cols-[auto_1fr] sm:items-center">
          <Skeleton className="size-36 justify-self-center" />
          <div className="space-y-3">
            <Skeleton className="h-5 w-full" />
            <Skeleton className="h-5 w-full" />
            <Skeleton className="h-5 w-full" />
          </div>
        </div>
      </div>
      <Skeleton className="h-10 w-full" />
      <PanelSkeleton rows={2} />
    </div>
  )
}
