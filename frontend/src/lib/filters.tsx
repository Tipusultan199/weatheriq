import { useQuery } from '@tanstack/react-query'
import { useMemo } from 'react'
import { useSearchParams } from 'react-router-dom'
import { DEMO, get, type Params } from './api'
import type { Meta } from './types'

export const useMeta = () => useQuery({ queryKey: ['meta'], queryFn: () => get<Meta>('meta'), staleTime: Infinity })

export type Dimension = 'family' | 'region' | 'channel'

/** The global filters live in the address, so a filtered view can be bookmarked and shared. */
export function useFilters() {
  const [search, setSearch] = useSearchParams()
  const { data: meta } = useMeta()
  return useMemo(() => {
    const period = search.get('period') ?? 'last_12'
    const preset = meta?.periods.find((p) => p.id === period)
    const start = period === 'custom' ? (search.get('start') ?? meta?.first_month) : preset?.start
    const end = period === 'custom' ? (search.get('end') ?? meta?.last_month) : preset?.end
    const params: Params = {
      start,
      end,
      family: search.get('family') ?? undefined,
      region: search.get('region') ?? undefined,
      channel: search.get('channel') ?? undefined,
    }
    const set = (change: Record<string, string | undefined>) =>
      setSearch(
        (old) => {
          const next = new URLSearchParams(old)
          if (DEMO) for (const k of ['period', 'family', 'region', 'channel']) next.delete(k) // recorded answers: one filter at a time
          for (const [k, v] of Object.entries(change)) {
            if (v) next.set(k, v)
            else next.delete(k)
          }
          return next
        },
        { replace: true },
      )
    return {
      period,
      params,
      set,
      active: (['family', 'region', 'channel'] as Dimension[]).filter((k) => params[k]),
      clear: () =>
        set({
          family: undefined,
          region: undefined,
          channel: undefined,
          period: undefined,
          start: undefined,
          end: undefined,
        }),
    }
  }, [search, setSearch, meta])
}

/** Data of a page that follows the filters. */
export function useFiltered<T>(path: string) {
  const { params } = useFilters()
  return useQuery({
    queryKey: [path, params],
    queryFn: () => get<T>(path, params),
    enabled: Boolean(params.start),
    placeholderData: (old) => old,
  })
}
/** Data of a page with a fixed period. */
export const useFixed = <T,>(path: string) => useQuery({ queryKey: [path], queryFn: () => get<T>(path) })
