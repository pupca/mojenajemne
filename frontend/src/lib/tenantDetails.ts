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

/**
 * The birth date (yyyy-mm-dd) in a rodné číslo, or null when it is incomplete or no date.
 * The same rules as the server (#62): women +50 on the month, since 2004 also +20 (+70);
 * nine digits 1900–1953, ten digits 54–99 → 1954–1999 and 00–53 → 2000–2053.
 */
export function birthDateFromRc(number: string): string | null {
  const digits = number.replace(/[\s/]/g, '')
  if (!/^\d{9,10}$/.test(digits)) return null
  const yy = Number(digits.slice(0, 2))
  let mm = Number(digits.slice(2, 4))
  const dd = Number(digits.slice(4, 6))
  const year = digits.length === 9 || yy >= 54 ? 1900 + yy : 2000 + yy
  if (mm > 50) mm -= 50
  if (mm > 20 && digits.length === 10 && year >= 2004) mm -= 20
  const date = new Date(Date.UTC(year, mm - 1, dd))
  if (date.getUTCFullYear() !== year || date.getUTCMonth() !== mm - 1 || date.getUTCDate() !== dd) return null
  return date.toISOString().slice(0, 10)
}

/**
 * Applies a change to the details and fills in the birth date from a rodné číslo, unless the
 * birth date was typed by hand (it is kept when it differs from what the old number gave).
 */
export function withBirthDate(before: ContractDetails, patch: Partial<ContractDetails>): ContractDetails {
  const after = { ...before, ...patch }
  if (after.id_kind !== 'birth_number' || 'birth_date' in patch) return after
  const derived = birthDateFromRc(after.id_number)
  const previous = before.id_kind === 'birth_number' ? birthDateFromRc(before.id_number) : null
  if (derived && (!before.birth_date || before.birth_date === previous)) after.birth_date = derived
  return after
}
