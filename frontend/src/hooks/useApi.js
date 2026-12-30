import { useCallback, useEffect, useState } from 'react'

/** Load data on mount. `load` must be a stable function that accepts an AbortSignal. */
export default function useApi(load) {
  const [state, setState] = useState({ data: null, error: null, loading: true })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal).then(
      (data) => setState({ data, error: null, loading: false }),
      (error) => {
        if (!controller.signal.aborted) setState({ data: null, error, loading: false })
      },
    )
    return () => controller.abort()
  }, [load, attempt])

  const retry = useCallback(() => {
    setState({ data: null, error: null, loading: true })
    setAttempt((n) => n + 1)
  }, [])

  // Reload while keeping the current data on screen.
  const refresh = useCallback(() => setAttempt((n) => n + 1), [])

  return { ...state, retry, refresh }
}
