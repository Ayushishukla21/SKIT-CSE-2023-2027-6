import { useCallback, useEffect, useRef, useState } from 'react'

/**
 * Runs an async API function and tracks loading / error / data.
 * - Stale responses (older request, unmounted component) are ignored.
 * - `reload()` re-runs it (used by every "Try again" button).
 * - Pass { enabled: false } to hold off until inputs are ready.
 */
export function useApi(fn, deps = [], { enabled = true } = {}) {
  const [state, setState] = useState({ data: null, error: null, loading: enabled })
  const latest = useRef(0)
  const fnRef = useRef(fn)
  fnRef.current = fn

  const run = useCallback(async () => {
    const id = ++latest.current
    setState((s) => ({ ...s, loading: true, error: null }))
    try {
      const data = await fnRef.current()
      if (id === latest.current) setState({ data, error: null, loading: false })
    } catch (error) {
      if (id === latest.current) setState({ data: null, error, loading: false })
    }
  }, [])

  useEffect(() => {
    if (!enabled) {
      latest.current++
      setState({ data: null, error: null, loading: false })
      return undefined
    }
    run()
    return () => {
      latest.current++
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, run, ...deps])

  return { ...state, reload: run }
}
