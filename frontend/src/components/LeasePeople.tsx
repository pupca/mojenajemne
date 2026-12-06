import { useState, type Dispatch, type FormEvent, type SetStateAction } from 'react'
import { ChevronRight, Plus, Trash2 } from 'lucide-react'
import { Checkbox } from '@/components/ui/checkbox'
import { Label } from '@/components/ui/label'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Button, Field, Notice } from './app-ui'
import { TenantContractFields } from './TenantContractFields'
import { api } from '../lib/api'
import type { CoTenant, Lease } from '../lib/types'
import { useSubmit } from '../lib/useSubmit'
import { type ContractDetails, detailsPayload, emptyDetails, withBirthDate } from '../lib/tenantDetails'

/** One person on a lease as typed in a form: the tenant or a co-tenant. */
export type Person = { id: number; name: string; email: string; phone: string; details: ContractDetails }

let nextPersonId = 1
export const person = (from?: CoTenant): Person => ({
  id: nextPersonId++,
  name: from?.name ?? '',
  email: from?.email ?? '',
  phone: from?.phone ?? '',
  details: from
    ? {
        birth_date: from.birth_date ?? '',
        id_kind: from.id_kind,
        id_number: from.id_number,
        permanent_address: from.permanent_address,
        delivery_address: from.delivery_address,
        vat_payer: from.vat_payer,
      }
    : emptyDetails(),
})

export const personPayload = (p: Person) => ({
  name: p.name.trim(),
  email: p.email.trim(),
  phone: p.phone.trim(),
  ...detailsPayload(p.details),
})

/**
 * Name, e-mail and phone, and the contract details behind a toggle. `errorKey` is where the
 * server puts this person's errors: "new_tenant" or "co_tenants.0".
 */
export function PersonFields({
  value,
  onChange,
  errors,
  errorKey,
  nameLabel,
  contactRequired,
  onRemove,
}: {
  value: Person
  onChange: (update: (p: Person) => Person) => void
  errors: Record<string, string>
  errorKey: string
  nameLabel: string
  contactRequired: boolean
  onRemove?: () => void
}) {
  const [open, setOpen] = useState(false)
  const id = `person-${value.id}`
  const optional = contactRequired ? '' : ' (nepovinné)'
  // Opens by itself when the server finds a mistake inside.
  const detailError = Object.keys(errors).some((k) => k.startsWith(`${errorKey}.`) && !/\.(name|email|phone)$/.test(k))
  return (
    <div className="grid items-start gap-3 sm:grid-cols-[1fr_1fr_12rem_auto]">
      <Field
        label={nameLabel}
        id={`${id}-name`}
        autoComplete="off"
        value={value.name}
        onChange={(e) => onChange((p) => ({ ...p, name: e.target.value }))}
        error={errors[`${errorKey}.name`]}
      />
      <Field
        label={`E-mail${optional}`}
        id={`${id}-email`}
        type="email"
        required={contactRequired}
        autoComplete="off"
        value={value.email}
        onChange={(e) => onChange((p) => ({ ...p, email: e.target.value }))}
        error={errors[`${errorKey}.email`]}
      />
      <Field
        label={`Telefon${optional}`}
        id={`${id}-phone`}
        type="tel"
        required={contactRequired}
        autoComplete="off"
        value={value.phone}
        onChange={(e) => onChange((p) => ({ ...p, phone: e.target.value }))}
        error={errors[`${errorKey}.phone`]}
      />
      {onRemove ? (
        <Button
          type="button"
          variant="ghost"
          className="text-muted-foreground sm:mt-5.5"
          aria-label={`Odebrat dalšího nájemníka ${value.name || ''}`.trim()}
          onClick={onRemove}
        >
          <Trash2 aria-hidden="true" />
          <span className="sm:sr-only">Odebrat</span>
        </Button>
      ) : (
        <span className="hidden w-10 sm:block" />
      )}
      <Collapsible className="sm:col-span-4" open={open || detailError} onOpenChange={setOpen}>
        <CollapsibleTrigger asChild>
          <Button type="button" variant="ghost" size="sm" className="group -ml-2 text-muted-foreground">
            <ChevronRight aria-hidden="true" className="transition-transform group-data-[state=open]:rotate-90" />
            Údaje do smlouvy (nepovinné)
          </Button>
        </CollapsibleTrigger>
        <CollapsibleContent className="pt-3">
          <TenantContractFields
            idPrefix={id}
            value={value.details}
            onChange={(patch) => onChange((p) => ({ ...p, details: withBirthDate(p.details, patch) }))}
            error={(field) => errors[`${errorKey}.${field}`]}
          />
        </CollapsibleContent>
      </Collapsible>
    </div>
  )
}

/** The other people renting with the tenant: only details of this lease, no own account (#78). */
export function CoTenantsEditor({
  people,
  setPeople,
  errors,
}: {
  people: Person[]
  setPeople: Dispatch<SetStateAction<Person[]>>
  errors: Record<string, string>
}) {
  return (
    <ul className="space-y-4">
      {people.map((p, i) => (
        <li key={p.id} className="border-t border-border pt-4">
          <PersonFields
            value={p}
            onChange={(update) => setPeople((ps) => ps.map((x) => (x.id === p.id ? update(x) : x)))}
            errors={errors}
            errorKey={`co_tenants.${i}`}
            nameLabel="Další nájemník"
            contactRequired={false}
            onRemove={() => setPeople((ps) => ps.filter((x) => x.id !== p.id))}
          />
        </li>
      ))}
      <li>
        <Button type="button" variant="secondary" onClick={() => setPeople((ps) => [...ps, person()])}>
          <Plus aria-hidden="true" />
          Přidat dalšího nájemníka
        </Button>
      </li>
    </ul>
  )
}

/** "Další nájemníci" of a lease: the whole list is saved at once. */
export function CoTenantsDialog({
  orgId,
  lease,
  open,
  onClose,
  onSaved,
}: {
  orgId: string
  lease: Lease
  open: boolean
  onClose: () => void
  onSaved: (message: string) => Promise<void> | void
}) {
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[92dvh] overflow-y-auto sm:max-w-3xl">
        {/* Mounted only while open: every opening starts from the saved list. */}
        {open && <CoTenantsForm orgId={orgId} lease={lease} onCancel={onClose} onSaved={onSaved} />}
      </DialogContent>
    </Dialog>
  )
}

function CoTenantsForm({
  orgId,
  lease,
  onCancel,
  onSaved,
}: {
  orgId: string
  lease: Lease
  onCancel: () => void
  onSaved: (message: string) => Promise<void> | void
}) {
  const [people, setPeople] = useState<Person[]>(() => lease.co_tenants.map((c) => person(c)))
  const { busy, error, errors, setErrors, run } = useSubmit(onSaved)

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const local: Record<string, string> = {}
    people.forEach((p, i) => {
      if (!p.name.trim()) local[`co_tenants.${i}.name`] = 'Zadejte jméno a příjmení.'
    })
    if (Object.keys(local).length) {
      setErrors(local)
      return
    }
    run(async () => {
      await api(`/api/orgs/${orgId}/leases/${lease.id}/`, {
        method: 'PATCH',
        json: { co_tenants: people.map(personPayload) },
      })
      return 'Další nájemníci jsou uložení.'
    })
  }

  return (
    <form onSubmit={submit} noValidate className="grid gap-4">
      <DialogHeader>
        <DialogTitle>Další nájemníci</DialogTitle>
        <DialogDescription>
          Lidé, kteří bydlí s nájemníkem a jsou uvedení ve smlouvě. Nemají přístup do portálu a nechodí jim e-maily.
        </DialogDescription>
      </DialogHeader>
      {error && <Notice tone="danger">{error}</Notice>}
      <CoTenantsEditor people={people} setPeople={setPeople} errors={errors} />
      <DialogFooter>
        <Button type="button" variant="secondary" onClick={onCancel}>
          Zrušit
        </Button>
        <Button type="submit" disabled={busy}>
          {busy ? 'Ukládám…' : 'Uložit'}
        </Button>
      </DialogFooter>
    </form>
  )
}

/** Which co-tenants sign a document too: in the tenant's portal account, after the tenant (#80). */
export function CoTenantSigners({
  idPrefix,
  coTenants,
  value,
  onChange,
}: {
  idPrefix: string
  coTenants: CoTenant[]
  value: string[]
  onChange: (ids: string[]) => void
}) {
  if (!coTenants.length) return null
  return (
    <fieldset className="space-y-1">
      <legend className="text-sm text-muted-foreground">
        Podepisují také další nájemníci, v portálu nájemníka po něm:
      </legend>
      {coTenants.map((c) => (
        <div key={c.id} className="flex min-h-11 items-center gap-2">
          <Checkbox
            id={`${idPrefix}-co-tenant-${c.id}`}
            checked={value.includes(c.id)}
            onCheckedChange={(v) => onChange(v === true ? [...value, c.id] : value.filter((id) => id !== c.id))}
          />
          <Label htmlFor={`${idPrefix}-co-tenant-${c.id}`} className="text-base font-normal">
            {c.name}
          </Label>
        </div>
      ))}
    </fieldset>
  )
}
