import type { Signature } from './types'

export function fileSize(bytes: number) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} kB`
  return `${(bytes / 1024 / 1024).toLocaleString('cs-CZ', { maximumFractionDigits: 1 })} MB`
}

/** Short state for the document list. */
export function signatureBadge(
  signature: Signature | null,
): { label: string; tone: 'success' | 'warning' | 'danger' } | null {
  if (!signature) return null
  if (signature.status === 'pending') {
    const signed = signature.signers.filter((s) => s.status === 'signed').length
    return { label: `Čeká na podpis · ${signed} z ${signature.signers.length}`, tone: 'warning' }
  }
  if (signature.status === 'completed')
    return { label: signature.method === 'external' ? 'Podepsáno mimo aplikaci' : 'Podepsáno', tone: 'success' }
  if (signature.status === 'declined') return { label: 'Podpis odmítnut', tone: 'danger' }
  return null
}
