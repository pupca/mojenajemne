import { useCallback, useEffect, useState } from 'react'
import { ApiError, api } from './api'

/** GET a resource; `reload` refetches. A 404 becomes a readable "not found" message. */
export function useApi<T>(url: string | null, notFound = 'Záznam neexistuje nebo k němu nemáte přístup.') {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')

  const reload = useCallback(async () => {
    if (!url) return
    try {
      setData(await api<T>(url))
      setError('')
    } catch (e) {
      setError(e instanceof ApiError && e.status === 404 ? notFound : 'Data se nepodařilo načíst.')
    }
  }, [url, notFound])

  useEffect(() => {
    void reload()
  }, [reload])

  return { data, error, reload }
}
