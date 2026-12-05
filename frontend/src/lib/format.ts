const czk = new Intl.NumberFormat('cs-CZ', {
  style: 'currency',
  currency: 'CZK',
  minimumFractionDigits: 0,
  maximumFractionDigits: 2,
})
const date = new Intl.DateTimeFormat('cs-CZ', { day: 'numeric', month: 'numeric', year: 'numeric' })
const month = new Intl.DateTimeFormat('cs-CZ', { month: 'long', year: 'numeric' })

/** Amounts travel as integer haléře. */
export const formatCzk = (halere: number) => czk.format(halere / 100)

export const formatDateTime = (iso: string) =>
  new Date(iso).toLocaleString('cs-CZ', { timeZone: 'Europe/Prague', dateStyle: 'medium', timeStyle: 'short' })

export const formatDate = (iso: string) => date.format(new Date(`${iso}T00:00:00`))

export function formatMonth(iso: string) {
  const text = month.format(new Date(`${iso}T00:00:00`))
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** "28 000" or "28 000,50" -> 2800000 / 2800050 haléřů. */
export function parseCzk(input: string): number | null {
  const normalized = input.replace(/\s| |Kč/g, '').replace(',', '.')
  if (!/^\d+(\.\d{1,2})?$/.test(normalized)) return null
  const [whole, fraction = ''] = normalized.split('.')
  return Number(whole) * 100 + Number(fraction.padEnd(2, '0'))
}

export const todayIso = () => new Date().toLocaleDateString('sv-SE')

/** Czech plural: plural(2, 'smlouva', 'smlouvy', 'smluv') -> 'smlouvy'. */
export function plural(n: number, one: string, few: string, many: string) {
  return n === 1 ? one : n >= 2 && n <= 4 ? few : many
}
