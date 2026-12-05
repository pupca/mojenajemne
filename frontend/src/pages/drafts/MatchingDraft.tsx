import { useState } from 'react'
import { ArrowRight, Sparkles, Upload } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { Label } from '@/components/ui/label'
import { Separator } from '@/components/ui/separator'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { useIsMobile } from '@/hooks/use-mobile'
import { cn } from '@/lib/utils'
import { Amount, PageHeader, ToneBadge } from '../../components/app-ui'
import { useBreadcrumbs } from '../../components/Layout'
import { DraftNotice } from './DraftNotice'
import { openItems, transactions, type BankTx } from './demo'

const CONFIDENCE = {
  high: { label: 'Jistý návrh', tone: 'success' },
  medium: { label: 'Ke kontrole', tone: 'warning' },
  none: { label: 'Bez návrhu', tone: 'neutral' },
} as const

function confidence(tx: BankTx) {
  return CONFIDENCE[tx.suggestion?.confidence ?? 'none']
}

function TxList({ selected, onSelect }: { selected: number; onSelect: (id: number) => void }) {
  return (
    <Card className="gap-0 py-0">
      <CardHeader className="border-b py-4">
        <CardTitle className="font-display text-lg font-bold">Nespárované platby</CardTitle>
        <CardDescription>Výpis Fio · import 4. 12. 2026 8:15</CardDescription>
      </CardHeader>
      <ul className="divide-y">
        {transactions.map((tx) => (
          <li key={tx.id}>
            <button
              type="button"
              aria-current={tx.id === selected ? 'true' : undefined}
              onClick={() => onSelect(tx.id)}
              className={cn(
                'grid w-full grid-cols-[1fr_auto] gap-x-4 gap-y-1 px-4 py-3 text-left transition-colors hover:bg-muted/60',
                tx.id === selected &&
                  'bg-sidebar-accent/70 shadow-[inset_3px_0_0_var(--primary)] hover:bg-sidebar-accent/70',
              )}
            >
              <span className="truncate font-semibold">{tx.counterparty}</span>
              <Amount value={tx.amount} className="text-right font-semibold" />
              <span className="truncate text-sm text-muted-foreground">
                {tx.date}
                {tx.vs ? ` · VS ${tx.vs}` : ' · bez VS'}
              </span>
              <span className="text-right">
                <ToneBadge tone={confidence(tx).tone} className="h-5 text-xs">
                  {confidence(tx).label}
                </ToneBadge>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </Card>
  )
}

function TxDetail({ tx }: { tx: BankTx }) {
  const [checked, setChecked] = useState<number[]>(tx.suggestion ? [1, 2] : [])
  const assigned = openItems.filter((i) => checked.includes(i.id)).reduce((s, i) => s + i.amount, 0)
  const rest = tx.amount - assigned
  return (
    <div className="space-y-5">
      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm sm:grid-cols-3">
        <div>
          <dt className="text-muted-foreground">Částka</dt>
          <dd className="font-display text-2xl font-extrabold">
            <Amount value={tx.amount} />
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Přijato</dt>
          <dd className="font-medium tabular">{tx.date}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Variabilní symbol</dt>
          <dd className="font-medium tabular">{tx.vs || '—'}</dd>
        </div>
        <div className="col-span-2 sm:col-span-3">
          <dt className="text-muted-foreground">Protiúčet a zpráva</dt>
          <dd className="font-medium tabular">
            {tx.account} · „{tx.message}“
          </dd>
        </div>
      </dl>

      {tx.suggestion ? (
        <div className="flex gap-3 rounded-lg bg-info-bg p-3 text-info-fg">
          <Sparkles aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          <div className="text-sm">
            <p className="font-semibold">
              Návrh: {tx.suggestion.lease} · {tx.suggestion.tenant}
            </p>
            <p>{tx.suggestion.reason}</p>
          </div>
        </div>
      ) : (
        <div className="rounded-lg bg-muted p-3 text-sm text-muted-foreground">
          Platbu se nepodařilo přiřadit. Vyberte smlouvu ručně nebo platbu označte jako nesouvisející.
        </div>
      )}

      {tx.suggestion && (
        <>
          <fieldset className="space-y-2">
            <legend className="mb-2 font-semibold">Otevřené položky smlouvy</legend>
            {openItems.map((item) => (
              <div key={item.id} className="flex items-center gap-3 rounded-lg px-3 py-2.5 ring-1 ring-border">
                <Checkbox
                  id={`item-${item.id}`}
                  checked={checked.includes(item.id)}
                  onCheckedChange={(on) => setChecked((c) => (on ? [...c, item.id] : c.filter((x) => x !== item.id)))}
                />
                <Label
                  htmlFor={`item-${item.id}`}
                  className="flex flex-1 flex-wrap justify-between gap-x-4 font-normal"
                >
                  <span>
                    {item.label}
                    <span className="block text-xs text-muted-foreground">splatnost {item.due}</span>
                  </span>
                  <Amount value={item.amount} className="font-medium" />
                </Label>
              </div>
            ))}
          </fieldset>

          <div className="rounded-lg bg-muted/70 p-4">
            <p className="mb-2 text-sm font-semibold">Po uložení</p>
            <dl className="grid grid-cols-[1fr_auto] gap-y-1 text-sm">
              <dt className="text-muted-foreground">Přiřazeno k položkám</dt>
              <dd className="text-right font-medium tabular">
                <Amount value={assigned} />
              </dd>
              <dt className="text-muted-foreground">
                {rest >= 0 ? 'Zůstane jako přeplatek' : 'Chybí do vybraných položek'}
              </dt>
              <dd className={cn('text-right font-medium tabular', rest < 0 && 'text-danger-fg')}>
                <Amount value={Math.abs(rest)} />
              </dd>
              <dt className="border-t pt-1 text-muted-foreground">Zůstatek smlouvy</dt>
              <dd className="flex items-center justify-end gap-2 border-t pt-1 text-right font-semibold tabular">
                <Amount value={27_000_00} className="text-muted-foreground line-through" />
                <ArrowRight aria-hidden="true" className="size-3.5" />
                <Amount value={27_000_00 - assigned} />
              </dd>
            </dl>
          </div>
        </>
      )}
    </div>
  )
}

function DetailActions() {
  return (
    <>
      <Button className="h-10 px-4">Spárovat platbu</Button>
      <Button variant="outline" className="h-10 px-4">
        Jiná smlouva…
      </Button>
      <Button variant="ghost" className="h-10 px-4 text-muted-foreground">
        Nesouvisí s nájmem
      </Button>
    </>
  )
}

export function MatchingDraft() {
  useBreadcrumbs([{ label: 'Platby a banka' }, { label: 'Párování' }])
  const isMobile = useIsMobile()
  const [selected, setSelected] = useState(transactions[0].id)
  const [sheetOpen, setSheetOpen] = useState(false)
  const tx = transactions.find((t) => t.id === selected)!

  return (
    <div className="space-y-6">
      <DraftNotice />
      <PageHeader
        title="Párování plateb"
        description="Přiřaďte příchozí platby k předpisům. Nic se neuloží bez vašeho potvrzení."
        actions={
          <Button variant="outline" className="h-10 px-4">
            <Upload aria-hidden="true" />
            Nahrát výpis
          </Button>
        }
      />
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(320px,420px)_1fr]">
        <TxList
          selected={selected}
          onSelect={(id) => {
            setSelected(id)
            if (isMobile) setSheetOpen(true)
          }}
        />
        {!isMobile && (
          <Card className="sticky top-20">
            <CardHeader>
              <CardTitle className="font-display text-xl font-bold">{tx.counterparty}</CardTitle>
              <CardDescription>Příchozí platba z bankovního výpisu</CardDescription>
            </CardHeader>
            <CardContent>
              <TxDetail key={tx.id} tx={tx} />
            </CardContent>
            <Separator />
            <CardFooter className="flex flex-wrap gap-2">
              <DetailActions />
            </CardFooter>
          </Card>
        )}
      </div>
      {isMobile && (
        <Sheet open={sheetOpen} onOpenChange={setSheetOpen}>
          <SheetContent side="bottom" className="max-h-[92dvh] overflow-y-auto rounded-t-xl">
            <SheetHeader>
              <SheetTitle className="font-display text-xl">{tx.counterparty}</SheetTitle>
              <SheetDescription>Příchozí platba z bankovního výpisu</SheetDescription>
            </SheetHeader>
            <div className="px-4">
              <TxDetail key={tx.id} tx={tx} />
            </div>
            <div className="flex flex-col gap-2 p-4">
              <DetailActions />
            </div>
          </SheetContent>
        </Sheet>
      )}
    </div>
  )
}
