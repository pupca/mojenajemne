import type {
  ButtonHTMLAttributes,
  HTMLAttributes,
  InputHTMLAttributes,
  ReactNode,
  SelectHTMLAttributes,
} from 'react'
import { formatCzk } from '../lib/format'
import type { MonthStatus } from '../lib/types'

export function Button({
  variant = 'primary',
  className = '',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'ghost' }) {
  const styles = {
    primary: 'bg-primary text-primary-foreground hover:bg-primary-hover',
    secondary: 'border border-input-border bg-surface text-foreground hover:bg-background',
    ghost: 'text-primary hover:bg-background underline-offset-2 hover:underline',
  }[variant]
  return (
    <button
      className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-[8px] px-4 font-semibold transition-colors disabled:opacity-60 ${styles} ${className}`}
      {...props}
    />
  )
}

export function Panel({
  children,
  className = '',
  ...props
}: HTMLAttributes<HTMLElement> & { children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-[12px] border border-border bg-surface p-4 sm:p-6 ${className}`} {...props}>
      {children}
    </section>
  )
}

export function Field({
  label,
  error,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label: string; error?: string }) {
  const id = props.id ?? props.name
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      <input
        id={id}
        aria-invalid={Boolean(error)}
        aria-describedby={error ? `${id}-error` : undefined}
        className="min-h-11 rounded-[8px] border border-input-border bg-surface px-3 tabular"
        {...props}
      />
      {error && (
        <p id={`${id}-error`} className="text-sm text-danger-fg">
          {error}
        </p>
      )}
    </div>
  )
}

export function SelectField({
  label,
  error,
  children,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement> & { label: string; error?: string }) {
  const id = props.id ?? props.name
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      <select
        id={id}
        aria-invalid={Boolean(error)}
        aria-describedby={error ? `${id}-error` : undefined}
        className="min-h-11 rounded-[8px] border border-input-border bg-surface px-3"
        {...props}
      >
        {children}
      </select>
      {error && (
        <p id={`${id}-error`} className="text-sm text-danger-fg">
          {error}
        </p>
      )}
    </div>
  )
}

export function Amount({ value, className = '' }: { value: number; className?: string }) {
  return <span className={`tabular whitespace-nowrap ${className}`}>{formatCzk(value)}</span>
}

const STATUS: Record<MonthStatus, { label: string; className: string }> = {
  paid: { label: 'Zaplaceno', className: 'bg-success-bg text-success-fg' },
  partially_paid: { label: 'Částečně uhrazeno', className: 'bg-warning-bg text-warning-fg' },
  partially_paid_overdue: {
    label: 'Částečně uhrazeno · po splatnosti',
    className: 'bg-danger-bg text-danger-fg',
  },
  overdue: { label: 'Po splatnosti', className: 'bg-danger-bg text-danger-fg' },
  due: { label: 'Čeká na úhradu', className: 'bg-info-bg text-info-fg' },
}

export function StatusBadge({ status }: { status: MonthStatus }) {
  const { label, className } = STATUS[status]
  return (
    <span className={`inline-block rounded-full px-3 py-1 text-sm font-medium ${className}`}>
      {label}
    </span>
  )
}

export function Notice({ tone, children }: { tone: 'success' | 'danger'; children: ReactNode }) {
  const className = tone === 'success' ? 'bg-success-bg text-success-fg' : 'bg-danger-bg text-danger-fg'
  return (
    <p role={tone === 'danger' ? 'alert' : 'status'} className={`rounded-[8px] px-4 py-3 ${className}`}>
      {children}
    </p>
  )
}
