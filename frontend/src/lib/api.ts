export class ApiError extends Error {
  status: number
  data: unknown

  constructor(status: number, data: unknown) {
    super(typeof data === 'object' && data && 'detail' in data ? String(data.detail) : `HTTP ${status}`)
    this.status = status
    this.data = data
  }
}

function csrfToken(): string {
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

/** Field errors from DRF as one readable line per field. */
export function fieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError) || typeof error.data !== 'object' || !error.data) return {}
  return Object.fromEntries(
    Object.entries(error.data as Record<string, unknown>).map(([k, v]) => [
      k,
      Array.isArray(v) ? v.join(' ') : String(v),
    ]),
  )
}
