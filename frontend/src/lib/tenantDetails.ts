import type { IdKind } from './types'

/** Tenant details written into the lease contract (#59). All optional. */
export type ContractDetails = {
  birth_date: string
  id_kind: IdKind
  id_number: string
  permanent_address: string
  delivery_address: string
  vat_payer: boolean
}

export const emptyDetails = (): ContractDetails => ({
  birth_date: '',
  id_kind: '',
  id_number: '',
  permanent_address: '',
  delivery_address: '',
  vat_payer: false,
})

export const ID_KIND_LABEL: Record<Exclude<IdKind, ''>, string> = {
  birth_number: 'Rodné číslo',
  passport: 'Pas',
}

/** The details as the API takes them (an empty date is no date). */
export function detailsPayload(d: ContractDetails) {
  return { ...d, birth_date: d.birth_date || null }
}
