import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, api } from './api'

/**
 * GET a resource; `reload` refetches. A 404 becomes a readable "not found" message.
 *
 * Only the answer to the latest request is used: when the URL changes (search as you type) or
 * `reload` runs again, an older, slower answer arriving later must not overwrite newer data (#116).
 */
export function useApi<T>(url: string | null, notFound = 'Záznam neexistuje nebo k němu nemáte přístup.') {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  const latest = useRef(0)

  const reload = useCallback(async () => {
    if (!url) return
    const request = ++latest.current
    try {
      const result = await api<T>(url)
      if (request !== latest.current) return
      setData(result)
      setError('')
    } catch (e) {
      if (request !== latest.current) return
      setError(e instanceof ApiError && e.status === 404 ? notFound : 'Data se nepodařilo načíst.')
    }
  }, [url, notFound])

  useEffect(() => {
    void reload()
  }, [reload])

  return { data, error, reload }
}
