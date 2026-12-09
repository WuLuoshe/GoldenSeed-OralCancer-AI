import { useCallback, useEffect, useRef, useState } from 'react'
import { breastApi } from '../services/breastApi'
import type { Workflow } from '../services/breastApi'

export function usePatientRecord(patientId?: string) {
  const [data, setData] = useState<Workflow | null>(null)
  const [loading, setLoading] = useState(Boolean(patientId))
  const [error, setError] = useState('')
  const version = useRef(0)

  const reload = useCallback(async () => {
    if (!patientId) {
      setData(null)
      setLoading(false)
      return
    }
    const current = ++version.current
    setLoading(true)
    setError('')
    try {
      const detail = await breastApi<Workflow>(
        '/workflow/patients/' + patientId
      )
      if (current === version.current) setData(detail)
    } catch (failure) {
      if (current === version.current) {
        setError((failure as Error).message)
        setData(null)
      }
    } finally {
      if (current === version.current) setLoading(false)
    }
  }, [patientId])

  useEffect(() => {
    setData(null)
    void reload()
    return () => {
      version.current++
    }
  }, [reload])

  return { data, loading, error, setError, reload }
}
