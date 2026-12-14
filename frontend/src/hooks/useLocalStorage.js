import { useCallback, useState } from 'react'

function read(key, initial, validate) {
  try {
    const raw = window.localStorage.getItem(key)
    if (raw === null) return initial
    const value = JSON.parse(raw)
    return validate && !validate(value) ? initial : value
  } catch {
    return initial // corrupt JSON or storage blocked
  }
}

/** useState that persists to localStorage; corrupt or invalid stored data falls back to `initial`. */
export function useLocalStorage(key, initial, validate) {
  const [value, setValue] = useState(() => read(key, initial, validate))

  const update = useCallback(
    (next) => {
      setValue((prev) => {
        const resolved = typeof next === 'function' ? next(prev) : next
        try {
          window.localStorage.setItem(key, JSON.stringify(resolved))
        } catch {
          /* storage full or blocked: keep working in memory */
        }
        return resolved
      })
    },
    [key]
  )

  return [value, update]
}
