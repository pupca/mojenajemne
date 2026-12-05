export class ApiError extends Error {
  status: number
  data: unknown

  constructor(status: number, data: unknown) {
    super(typeof data === 'object' && data && 'detail' in data ? String(data.detail) : `HTTP ${status}`)
    this.status = status
    this.data = data
  }
}

export function csrfToken(): string {
  return document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1] ?? ''
}

export async function api<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, ...rest } = init
  const headers = new Headers(rest.headers)
  if (json !== undefined) headers.set('Content-Type', 'application/json')
  if (rest.method && rest.method !== 'GET') headers.set('X-CSRFToken', csrfToken())
  const response = await fetch(path, {
    credentials: 'same-origin',
    ...rest,
    headers,
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  })
  if (response.status === 204) return undefined as T
  const data = await response.json().catch(() => null)
  if (!response.ok) throw new ApiError(response.status, data)
  return data as T
}

/**
 * Field errors from DRF as one readable line per field. Nested errors are flattened to dotted
 * keys: `new_property.name`, `changes.0.amount`.
 */
export function fieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError) || typeof error.data !== 'object' || !error.data) return {}
  const out: Record<string, string> = {}
  const walk = (value: unknown, key: string) => {
    if (Array.isArray(value) && value.every((v) => typeof v === 'string')) {
      out[key || 'detail'] = value.join(' ')
    } else if (Array.isArray(value)) {
      value.forEach((v, i) => walk(v, key ? `${key}.${i}` : String(i)))
    } else if (value && typeof value === 'object') {
      for (const [k, v] of Object.entries(value)) {
        walk(v, k === 'non_field_errors' ? key : key ? `${key}.${k}` : k)
      }
    } else if (value !== null && value !== undefined && value !== '') {
      out[key || 'detail'] = String(value)
    }
  }
  walk(error.data, '')
  return out
}
