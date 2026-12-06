/* Pronajímatel a kontakty (#100): who the tenants rent from and whom they call. */
import { useState, type FormEvent } from 'react'
import { ArrowDown, ArrowUp, Mail, MoreHorizontal, Pencil, Phone, Plus, Trash2, UserRound } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { Field, Notice, PageHeader, Panel, SelectField, ToneBadge } from '../components/app-ui'
import { useBreadcrumbs } from '../components/Layout'
import { ApiError, api } from '../lib/api'
import type { Contact, Landlord, Member } from '../lib/types'
import { useApi } from '../lib/useApi'
import { useSubmit } from '../lib/useSubmit'
import { useSession } from '../session'

export function OrganizationLandlord() {
  const { organization } = useSession()
  const base = organization ? `/api/orgs/${organization.id}/` : null
  const landlord = useApi<Landlord>(base && `${base}landlord/`)
  const contacts = useApi<Contact[]>(base && `${base}contacts/`)
  const [message, setMessage] = useState('')
  useBreadcrumbs([{ label: 'Pronajímatel a kontakty' }])
  const canEdit = landlord.data?.can_edit ?? false

  return (
    <div className="space-y-6">
      <PageHeader
        title="Pronajímatel a kontakty"
        description={
          canEdit || !landlord.data
            ? 'Kdo nájemníkům pronajímá a komu se mají ozvat. Údaje uvidí nájemníci v portálu.'
            : 'Kdo nájemníkům pronajímá a komu se mají ozvat. Údaje mění vlastník organizace.'
        }
      />
      {message && <Notice tone="success">{message}</Notice>}
      {(landlord.error || contacts.error) && <Notice tone="danger">{landlord.error || contacts.error}</Notice>}
      {!landlord.data && !landlord.error && <Skeleton className="h-80 w-full" />}
      {landlord.data && base && (
        <LandlordForm
          key={JSON.stringify(landlord.data)}
          landlord={landlord.data}
          url={`${base}landlord/update/`}
          onSaved={(text) => {
            setMessage(text)
            void landlord.reload()
          }}
        />
      )}
      {contacts.data && base && (
        <Contacts
          contacts={contacts.data}
          base={base}
          canEdit={canEdit}
          onChanged={(text) => {
            setMessage(text)
            void contacts.reload()
          }}
        />
      )}
    </div>
  )
}

function LandlordForm({ landlord, url, onSaved }: { landlord: Landlord; url: string; onSaved: (msg: string) => void }) {
  const { organization } = useSession()
  const [kind, setKind] = useState(landlord.landlord_kind)
  const { busy, error, errors, run } = useSubmit(onSaved)
  const disabled = !landlord.can_edit
  const company = kind === 'company'

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const value = (name: string) => String(form.get(name) ?? '').trim()
    run(async () => {
      await api(url, {
        method: 'PATCH',
        json: {
          landlord_kind: kind,
          landlord_name: value('landlord_name'),
          ico: value('ico'),
          dic: value('dic'),
          address: value('address'),
          contact_email: value('contact_email'),
          contact_phone: value('contact_phone'),
        },
      })
      return 'Údaje pronajímatele jsou uložené.'
    })
  }

  return (
    <Panel aria-labelledby="landlord-heading">
      <form onSubmit={submit} noValidate className="grid gap-4">
        <div>
          <h2 id="landlord-heading" className="font-display text-lg font-bold">
            Pronajímatel
          </h2>
          <p className="text-sm text-muted-foreground">Jak se nájemníkům představíte.</p>
        </div>
        {error && <Notice tone="danger">{error}</Notice>}
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectField
            label="Pronajímatel je"
            id="landlord-kind"
            value={kind}
            disabled={disabled}
            onChange={(e) => setKind(e.target.value as Landlord['landlord_kind'])}
            error={errors.landlord_kind}
          >
            <option value="person">Fyzická osoba</option>
            <option value="company">Firma</option>
          </SelectField>
          <Field
            label={company ? 'Název firmy' : 'Jméno a příjmení'}
            name="landlord_name"
            id="landlord-name"
            defaultValue={landlord.landlord_name}
            placeholder={organization?.name}
            disabled={disabled}
            autoComplete="off"
            error={errors.landlord_name}
          />
          <Field
            label={company ? 'IČ' : 'IČ (nepovinné)'}
            name="ico"
            id="landlord-ico"
            defaultValue={landlord.ico}
            inputMode="numeric"
            disabled={disabled}
            autoComplete="off"
            error={errors.ico}
          />
          <Field
            label="DIČ (nepovinné)"
            name="dic"
            id="landlord-dic"
            defaultValue={landlord.dic}
            placeholder="CZ12345678"
            disabled={disabled}
            autoComplete="off"
            error={errors.dic}
          />
          <div className="sm:col-span-2">
            <Field
              label={company ? 'Sídlo' : 'Adresa'}
              name="address"
              id="landlord-address"
              defaultValue={landlord.address}
              placeholder="Ulice 12, 110 00 Praha 1"
              disabled={disabled}
              autoComplete="off"
              error={errors.address}
            />
          </div>
          <Field
            label="E-mail pro nájemníky"
            name="contact_email"
            id="landlord-email"
            type="email"
            defaultValue={landlord.contact_email}
            disabled={disabled}
            autoComplete="off"
            error={errors.contact_email}
          />
          <Field
            label="Telefon pro nájemníky"
            name="contact_phone"
            id="landlord-phone"
            type="tel"
            defaultValue={landlord.contact_phone}
            placeholder="+420 777 000 111"
            disabled={disabled}
            autoComplete="off"
            error={errors.contact_phone}
          />
        </div>
        {!disabled && (
          <div>
            <Button type="submit" className="h-10 px-4 hover:bg-primary-hover" disabled={busy}>
              {busy ? 'Ukládám…' : 'Uložit údaje'}
            </Button>
          </div>
        )}
      </form>
    </Panel>
  )
}

function Contacts({
  contacts,
  base,
  canEdit,
  onChanged,
}: {
  contacts: Contact[]
  base: string
  canEdit: boolean
  onChanged: (msg: string) => void
}) {
  const [editing, setEditing] = useState<Contact | 'new' | null>(null)
  const [removing, setRemoving] = useState<Contact | null>(null)
  const [error, setError] = useState('')
  const url = `${base}contacts/`

  async function act(request: () => Promise<unknown>, text: string) {
    setError('')
    try {
      await request()
      onChanged(text)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Změna se nepodařila.')
    }
  }
  const move = (c: Contact, direction: 'up' | 'down') =>
    act(
      () => api(`${url}${c.id}/move/`, { method: 'POST', json: { direction } }),
      `${c.name} je ${direction === 'up' ? 'výš' : 'níž'} v pořadí.`,
    )

  return (
    <Panel aria-labelledby="contacts-heading" className="grid gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="contacts-heading" className="font-display text-lg font-bold">
            Kontaktní osoby
          </h2>
          <p className="text-sm text-muted-foreground">
            Komu se nájemníci ozvou. Nemusí mít v aplikaci účet. Nájemníci je uvidí v tomto pořadí.
          </p>
        </div>
        {canEdit && (
          <Button variant="outline" className="h-10 px-4" onClick={() => setEditing('new')}>
            <Plus aria-hidden="true" />
            Přidat kontakt
          </Button>
        )}
      </div>
      {error && <Notice tone="danger">{error}</Notice>}
      {contacts.length === 0 ? (
        <p className="text-muted-foreground">Zatím žádné kontaktní osoby.</p>
      ) : (
        <ul className="divide-y rounded-lg ring-1 ring-border" aria-label="Kontaktní osoby">
          {contacts.map((c, index) => (
            <li key={c.id} className="flex flex-wrap items-center gap-3 p-3 sm:flex-nowrap">
              <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-muted text-muted-foreground">
                <UserRound aria-hidden="true" className="size-4" />
              </span>
              <div className="min-w-0 flex-1">
                <p className="font-semibold">
                  {c.name}
                  {c.role && <span className="font-normal text-muted-foreground"> · {c.role}</span>}
                </p>
                <p className="flex flex-wrap gap-x-4 text-sm text-muted-foreground">
                  {c.phone && (
                    <span className="inline-flex items-center gap-1">
                      <Phone aria-hidden="true" className="size-3.5" />
                      {c.phone}
                    </span>
                  )}
                  {c.email && (
                    <span className="inline-flex items-center gap-1 break-all">
                      <Mail aria-hidden="true" className="size-3.5" />
                      {c.email}
                    </span>
                  )}
                </p>
              </div>
              {!c.public && <ToneBadge tone="neutral">Jen pro správce</ToneBadge>}
              {canEdit && (
                <div className="flex items-center gap-1">
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Posunout ${c.name} výš`}
                    disabled={index === 0}
                    onClick={() => void move(c, 'up')}
                  >
                    <ArrowUp aria-hidden="true" />
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    aria-label={`Posunout ${c.name} níž`}
                    disabled={index === contacts.length - 1}
                    onClick={() => void move(c, 'down')}
                  >
                    <ArrowDown aria-hidden="true" />
                  </Button>
                  <DropdownMenu>
                    <DropdownMenuTrigger asChild>
                      <Button variant="ghost" size="icon-sm" aria-label={`Akce pro ${c.name}`}>
                        <MoreHorizontal aria-hidden="true" />
                      </Button>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end">
                      <DropdownMenuItem onSelect={() => setEditing(c)}>
                        <Pencil aria-hidden="true" />
                        Upravit
                      </DropdownMenuItem>
                      <DropdownMenuItem variant="destructive" onSelect={() => setRemoving(c)}>
                        <Trash2 aria-hidden="true" />
                        Smazat
                      </DropdownMenuItem>
                    </DropdownMenuContent>
                  </DropdownMenu>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      <ContactDialog
        contact={editing}
        url={url}
        membersUrl={`${base}members/`}
        onClose={() => setEditing(null)}
        onDone={(text) => {
          setEditing(null)
          onChanged(text)
        }}
      />
      <Dialog open={removing !== null} onOpenChange={(o) => !o && setRemoving(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Smazat kontakt {removing?.name}?</DialogTitle>
            <DialogDescription>Nájemníci ho přestanou vidět. Přidat ho můžete znovu.</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline" className="h-10 px-4">
                Ponechat
              </Button>
            </DialogClose>
            <Button
              className="h-10 bg-destructive px-4 text-white hover:bg-destructive/90"
              onClick={() => {
                const c = removing
                setRemoving(null)
                if (c) void act(() => api(`${url}${c.id}/`, { method: 'DELETE' }), `Kontakt ${c.name} je smazaný.`)
              }}
            >
              Smazat
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Panel>
  )
}

function ContactDialog({
  contact,
  url,
  membersUrl,
  onClose,
  onDone,
}: {
  contact: Contact | 'new' | null
  url: string
  membersUrl: string
  onClose: () => void
  onDone: (msg: string) => void
}) {
  return (
    <Dialog open={contact !== null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        {contact && (
          <ContactForm
            key={contact === 'new' ? 'new' : contact.id}
            contact={contact === 'new' ? null : contact}
            url={url}
            membersUrl={membersUrl}
            onClose={onClose}
            onDone={onDone}
          />
        )}
      </DialogContent>
    </Dialog>
  )
}

function ContactForm({
  contact,
  url,
  membersUrl,
  onClose,
  onDone,
}: {
  contact: Contact | null
  url: string
  membersUrl: string
  onClose: () => void
  onDone: (msg: string) => void
}) {
  const { data: members } = useApi<Member[]>(contact ? null : membersUrl)
  const [prefill, setPrefill] = useState<{ name: string; email: string } | null>(null)
  const [isPublic, setIsPublic] = useState(contact?.public ?? true)
  const { busy, error, errors, run } = useSubmit(onDone)
  const initial = contact ?? { name: '', role: '', phone: '', email: '' }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const value = (name: string) => String(form.get(name) ?? '').trim()
    const payload = {
      name: value('name'),
      role: value('role'),
      phone: value('phone'),
      email: value('email'),
      public: isPublic,
    }
    run(async () => {
      const saved = await api<Contact>(contact ? `${url}${contact.id}/` : url, {
        method: contact ? 'PATCH' : 'POST',
        json: payload,
      })
      return contact ? `Kontakt ${saved.name} je upravený.` : `Kontakt ${saved.name} je přidaný.`
    })
  }

  return (
    <form onSubmit={submit} noValidate className="grid gap-4">
      <DialogHeader>
        <DialogTitle>{contact ? `Upravit kontakt ${contact.name}` : 'Přidat kontakt'}</DialogTitle>
        <DialogDescription>Vyplňte aspoň telefon, nebo e-mail.</DialogDescription>
      </DialogHeader>
      {error && <Notice tone="danger">{error}</Notice>}
      {!contact && members && members.length > 0 && (
        <SelectField
          label="Předvyplnit ze správce (nepovinné)"
          id="contact-prefill"
          value={prefill?.email ?? ''}
          onChange={(e) => {
            const m = members.find((x) => x.email === e.target.value)
            setPrefill(m ? { name: m.name, email: m.email } : null)
          }}
        >
          <option value="">Nikdo, vyplním sám</option>
          {members.map((m) => (
            <option key={m.id} value={m.email}>
              {m.name}
            </option>
          ))}
        </SelectField>
      )}
      {/* Remounted with the chosen manager so the prefilled values show. */}
      <div key={prefill?.email ?? ''} className="grid gap-4">
        <Field
          label="Jméno a příjmení"
          name="name"
          id="contact-name"
          required
          autoComplete="off"
          defaultValue={prefill?.name ?? initial.name}
          error={errors.name}
        />
        <Field
          label="Role (nepovinné)"
          name="role"
          id="contact-role"
          placeholder="správce, údržba, účetnictví"
          autoComplete="off"
          defaultValue={initial.role}
          error={errors.role}
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <Field
            label="Telefon"
            name="phone"
            id="contact-phone"
            type="tel"
            autoComplete="off"
            defaultValue={initial.phone}
            error={errors.phone}
          />
          <Field
            label="E-mail"
            name="email"
            id="contact-email"
            type="email"
            autoComplete="off"
            defaultValue={prefill?.email ?? initial.email}
            error={errors.email}
          />
        </div>
      </div>
      <div className="flex items-start gap-3">
        <Checkbox
          id="contact-public"
          className="mt-1"
          checked={isPublic}
          aria-describedby="contact-public-hint"
          onCheckedChange={(v) => setIsPublic(v === true)}
        />
        <div className="grid gap-0.5">
          <Label htmlFor="contact-public" className="text-base font-medium">
            Ukázat nájemníkům
          </Label>
          <p id="contact-public-hint" className="text-sm text-muted-foreground">
            Bez zaškrtnutí kontakt vidí jen správci.
          </p>
        </div>
      </div>
      <DialogFooter>
        <Button type="button" variant="outline" className="h-10 px-4" onClick={onClose}>
          Zrušit
        </Button>
        <Button type="submit" className="h-10 px-4 hover:bg-primary-hover" disabled={busy}>
          {busy ? 'Ukládám…' : contact ? 'Uložit' : 'Přidat'}
        </Button>
      </DialogFooter>
    </form>
  )
}
