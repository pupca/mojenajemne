import { ChevronRight } from 'lucide-react'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Amount, StatusBadge } from './app-ui'
import { formatDate, formatMonth } from '../lib/format'
import type { Balance } from '../lib/types'

export function LeaseHistory({ balance }: { balance: Balance }) {
  return (
    <div className="mt-4 overflow-hidden rounded-lg ring-1 ring-border">
      <Table>
        <TableHeader className="bg-muted/60">
          <TableRow>
            <TableHead className="pl-3">Období</TableHead>
            <TableHead className="hidden text-right sm:table-cell">Předepsáno</TableHead>
            <TableHead className="text-right">Uhrazeno</TableHead>
            <TableHead className="hidden pr-3 sm:table-cell">Stav</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {balance.history.map((row) => (
            <TableRow key={row.period} className="align-top hover:bg-transparent">
              <TableCell className="py-3 pl-3 whitespace-normal">
                <Collapsible>
                  <CollapsibleTrigger className="group flex items-center gap-1 font-medium whitespace-nowrap">
                    <ChevronRight
                      aria-hidden="true"
                      className="size-4 text-muted-foreground transition-transform group-data-[state=open]:rotate-90"
                    />
                    {formatMonth(row.period)}
                  </CollapsibleTrigger>
                  <CollapsibleContent>
                    <ul className="mt-2 space-y-1 pl-5 text-sm text-muted-foreground">
                      {row.items.map((item) => (
                        <li key={item.id} className="flex justify-between gap-4">
                          <span>{item.label}</span>
                          <Amount value={item.amount} />
                        </li>
                      ))}
                      <li>Splatnost {formatDate(row.due_date)}</li>
                    </ul>
                  </CollapsibleContent>
                </Collapsible>
                <div className="mt-2 pl-5 sm:hidden">
                  <StatusBadge status={row.status} />
                </div>
              </TableCell>
              <TableCell className="hidden py-3 text-right sm:table-cell">
                <Amount value={row.charged} />
              </TableCell>
              <TableCell className="py-3 text-right">
                <Amount value={row.paid} className="font-medium" />
                <p className="text-sm text-muted-foreground sm:hidden">
                  z <Amount value={row.charged} />
                </p>
              </TableCell>
              <TableCell className="hidden py-3 pr-3 sm:table-cell">
                <StatusBadge status={row.status} />
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}
