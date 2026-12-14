import { useCallback, useEffect, useRef, useState } from 'react'
import { compareProduct } from '../services/api'

/**
 * Loads GET /compare for many products, with a short in-memory cache so changing
 * filters or sort order never refetches, and at most CONCURRENCY requests in flight.
 * Failed products are reported in `errors`; they are never replaced with guessed prices.
 */
const CACHE_MS = 60_000
const CONCURRENCY = 4
const cache = new Map() // id -> { at, data }

export function clearComparisonCache() {
  cache.clear()
}

export function useComparisons(ids) {
  const key = ids.join(',')
  const [state, setState] = useState({ byId: {}, errors: {}, loading: ids.length > 0 })
  const run = useRef(0)

  const load = useCallback(
    async (force = false) => {
      const wanted = key ? key.split(',').map(Number) : []
      const id = ++run.current
      const byId = {}
      const errors = {}
      const todo = []
      for (const pid of wanted) {
        const hit = cache.get(pid)
        if (!force && hit && Date.now() - hit.at < CACHE_MS) byId[pid] = hit.data
        else todo.push(pid)
      }
      setState({ byId: { ...byId }, errors: {}, loading: todo.length > 0 })
      const queue = [...todo]
      const worker = async () => {
        while (queue.length) {
          const pid = queue.shift()
          try {
            const data = await compareProduct(pid)
            cache.set(pid, { at: Date.now(), data })
            byId[pid] = data
          } catch (err) {
            errors[pid] = err
          }
          if (id === run.current) setState({ byId: { ...byId }, errors: { ...errors }, loading: queue.length > 0 })
        }
      }
      await Promise.all(Array.from({ length: Math.min(CONCURRENCY, todo.length) }, worker))
      if (id === run.current) setState({ byId: { ...byId }, errors: { ...errors }, loading: false })
    },
    [key]
  )

  useEffect(() => {
    load()
    return () => {
      run.current++
    }
  }, [load])

  return { ...state, reload: () => load(true) }
}
