/*
 * App-level building blocks on top of shadcn/ui primitives (src/components/ui).
 * Pages use these so labels, error wiring and status colours stay consistent.
 */
import type { ComponentProps, HTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from 'react'
import { CircleAlert, CircleCheck } from 'lucide-react'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button as UiButton } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { NativeSelect } from '@/components/ui/native-select'
import { cn } from '@/lib/utils'
import { formatCzk } from '../lib/format'
import type { MonthStatus } from '../lib/types'

const VARIANT = {
  primary: 'default',
  secondary: 'outline',
  ghost: 'ghost',
  link: 'link',
  danger: 'destructive',
} as const

/** shadcn Button with the app's variant names and a comfortable default height. */
export function Button({
  variant = 'primary',
  size = 'lg',
  className,
  ...props
}: Omit<ComponentProps<typeof UiButton>, 'variant'> & { variant?: keyof typeof VARIANT }) {
  return (
    <UiButton
      variant={VARIANT[variant]}
      size={size}
      className={cn(size === 'lg' && 'h-10 px-4', variant === 'primary' && 'hover:bg-primary-hover', className)}
      {...props}
    />
  )
}

/** Card-like section. Kept as <section> so aria-labelledby gives it a region role. */
export function Panel({ children, className, ...props }: HTMLAttributes<HTMLElement> & { children: ReactNode }) {
  return (
    <section
      className={cn('rounded-xl bg-card p-4 text-card-foreground shadow-xs ring-1 ring-border sm:p-6', className)}
      {...props}
    >
      {children}
    </section>
  )
}

function FieldError({ id, error }: { id: string; error?: string }) {
  if (!error) return null
  return (
    <p id={`${id}-error`} className="text-sm text-danger-fg">
      {error}
    </p>
  )
}

export function Field({
  label,
  error,
  className,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label: string; error?: string }) {
  const id = (props.id ?? props.name)!
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      <Input
        id={id}
        aria-invalid={Boolean(error) || undefined}
        aria-describedby={error ? `${id}-error` : undefined}
        className={cn('h-10 bg-card tabular', className)}
        {...props}
      />
      <FieldError id={id} error={error} />
    </div>
  )
}

/** Native <select> styled by shadcn: keeps keyboard/mobile pickers and label wiring simple. */
export function SelectField({
  label,
  error,
  children,
  className,
  ...props
}: Omit<SelectHTMLAttributes<HTMLSelectElement>, 'size'> & { label: string; error?: string }) {
  const id = (props.id ?? props.name)!
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      <NativeSelect
        id={id}
        aria-invalid={Boolean(error) || undefined}
        aria-describedby={error ? `${id}-error` : undefined}
        className={cn('w-full [&>select]:h-10 [&>select]:bg-card', className)}
        {...props}
      >
        {children}
      </NativeSelect>
      <FieldError id={id} error={error} />
    </div>
  )
}

export function Amount({ value, className }: { value: number; className?: string }) {
  return <span className={cn('tabular whitespace-nowrap', className)}>{formatCzk(value)}</span>
}

export const TONE = {
  success: 'bg-success-bg text-success-fg',
  warning: 'bg-warning-bg text-warning-fg',
  danger: 'bg-danger-bg text-danger-fg',
  info: 'bg-info-bg text-info-fg',
  neutral: 'bg-muted text-muted-foreground',
  brand: 'bg-brand text-brand-foreground',
} as const

export function ToneBadge({
  tone,
  children,
  className,
}: {
  tone: keyof typeof TONE
  children: ReactNode
  className?: string
}) {
  return <Badge className={cn('h-6 px-2.5 text-[0.8rem]', TONE[tone], className)}>{children}</Badge>
}

const STATUS: Record<MonthStatus, { label: string; tone: keyof typeof TONE }> = {
  paid: { label: 'Zaplaceno', tone: 'success' },
  partially_paid: { label: 'Částečně uhrazeno', tone: 'info' },
  partially_paid_overdue: { label: 'Částečně uhrazeno · po splatnosti', tone: 'danger' },
  overdue: { label: 'Po splatnosti', tone: 'danger' },
  due: { label: 'Čeká na úhradu', tone: 'info' },
}

export function StatusBadge({ status }: { status: MonthStatus }) {
  const { label, tone } = STATUS[status]
  return <ToneBadge tone={tone}>{label}</ToneBadge>
}

export function Notice({ tone, children }: { tone: 'success' | 'danger'; children: ReactNode }) {
  const Icon = tone === 'success' ? CircleCheck : CircleAlert
  return (
    <Alert
      role={tone === 'danger' ? 'alert' : 'status'}
      className={cn('border-0', tone === 'success' ? TONE.success : TONE.danger)}
    >
      <Icon aria-hidden="true" />
      <AlertDescription className="text-current">{children}</AlertDescription>
    </Alert>
  )
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string
  description?: ReactNode
  actions?: ReactNode
}) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div className="space-y-1">
        <h1 className="font-display text-2xl font-bold tracking-tight sm:text-3xl">{title}</h1>
        {description && <p className="text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </header>
  )
}
