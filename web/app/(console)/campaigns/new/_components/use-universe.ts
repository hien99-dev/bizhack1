"use client"

import { useEffect, useState } from "react"

import { getUniverseEstimateAction } from "@/lib/data/actions"
import type { CountryCode, IcpKey, UniverseEstimate } from "@/lib/types"

import { getIcpBreakdownAction, type IcpUniverse } from "../actions"

/**
 * Wizard data hooks. Results are cached per session (module-level maps), loading is derived from
 * "the key we have data for ≠ the key we want", and the last good value stays on screen while a
 * new one loads, so panels never collapse or jump.
 */

const estimateCache = new Map<string, UniverseEstimate>()
const breakdownCache = new Map<CountryCode, IcpUniverse[]>()

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms)
    return () => clearTimeout(t)
  }, [value, ms])
  return v
}

export interface AsyncValue<T> {
  /** Value for the current key, or the last good value while the current one loads. */
  data: T | undefined
  /** True while the current key's value is in flight (data may be stale). */
  loading: boolean
  /** Error for the current key. */
  error: string | null
  retry: () => void
}

export function estimateKey(country: CountryCode, icps: IcpKey[]): string | null {
  return icps.length ? `${country}|${[...icps].sort().join(",")}` : null
}

export function useUniverseEstimate(country: CountryCode, icps: IcpKey[]): AsyncValue<UniverseEstimate> {
  const key = estimateKey(country, icps)
  const debouncedKey = useDebounced(key, 250)
  const [result, setResult] = useState<{ key: string; data?: UniverseEstimate; error?: string } | null>(null)
  const [last, setLast] = useState<UniverseEstimate | undefined>(undefined)
  const [nonce, setNonce] = useState(0)

  useEffect(() => {
    if (!debouncedKey || estimateCache.has(debouncedKey)) return
    let cancelled = false
    const [c, list] = debouncedKey.split("|")
    getUniverseEstimateAction(c as CountryCode, list.split(",") as IcpKey[]).then((res) => {
      if (cancelled) return
      if (res.ok) {
        estimateCache.set(debouncedKey, res.data)
        setResult({ key: debouncedKey, data: res.data })
        setLast(res.data)
      } else {
        setResult({ key: debouncedKey, error: res.error })
      }
    })
    return () => {
      cancelled = true
    }
  }, [debouncedKey, nonce])

  const cached = key ? estimateCache.get(key) : undefined
  const error = key && result?.key === key && result.error ? result.error : null
  return {
    data: key ? (cached ?? last) : undefined,
    loading: Boolean(key) && !cached && !error,
    error,
    retry: () => {
      setResult(null)
      setNonce((n) => n + 1)
    },
  }
}

export function useIcpBreakdown(country: CountryCode, initial?: { country: CountryCode; data: IcpUniverse[] }): AsyncValue<Map<IcpKey, IcpUniverse>> {
  const seeded = initial?.country === country ? initial.data : undefined
  const [result, setResult] = useState<{ country: CountryCode; error?: string; data?: IcpUniverse[] } | null>(null)
  const [nonce, setNonce] = useState(0)

  useEffect(() => {
    if (seeded || breakdownCache.has(country)) return
    let cancelled = false
    getIcpBreakdownAction(country).then((res) => {
      if (cancelled) return
      if (res.ok) {
        breakdownCache.set(country, res.data)
        setResult({ country, data: res.data })
      } else setResult({ country, error: res.error })
    })
    return () => {
      cancelled = true
    }
  }, [country, nonce, seeded])

  const list = seeded ?? breakdownCache.get(country) ?? (result?.country === country ? result.data : undefined)
  const error = result?.country === country && result.error ? result.error : null
  return {
    data: list ? new Map(list.map((x) => [x.icp_key, x])) : undefined,
    loading: !list && !error,
    error,
    retry: () => {
      setResult(null)
      setNonce((n) => n + 1)
    },
  }
}
