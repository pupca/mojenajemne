import { FlaskConical } from 'lucide-react'
import { cn } from '@/lib/utils'

/** Marks a design draft: the screen shows invented data and its actions do nothing. */
export function DraftNotice({ className }: { className?: string }) {
  return (
    <p className={cn('flex items-center gap-2 rounded-lg bg-brand px-3 py-2 text-sm text-brand-foreground', className)}>
      <FlaskConical aria-hidden="true" className="size-4 shrink-0" />
      <span>
        <strong className="font-semibold">Návrh obrazovky.</strong> Ukázková data, akce zatím nic neukládají.
      </span>
    </p>
  )
}
