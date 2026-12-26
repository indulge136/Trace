import { onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { api } from '@/api/client'
import { localInput } from '@/time'
import { useApp } from '@/store'
import type { components } from '../../../../contracts/schema'

type Page = components['schemas']['JournalPage']
export type Entry = Page['items'][number]
export type Location = NonNullable<Entry['place']>
export type Period = { since: string; until: string }
export type Spot = Location & { entries: Entry[]; minutes: number; days: number }
export const dayOf = (entry: Entry) => entry.occurred_at.slice(0, 10)
export const within = (entry: Entry, range: Period) =>
  dayOf(entry) >= range.since && dayOf(entry) <= range.until
export const dayLength = 86400000
export function shift(day: string, by: number) {
  return new Date(Date.parse(day) + by * dayLength).toISOString().slice(0, 10)
}
export function dateLabel(day: string) {
  return day.slice(5, 7).replace(/^0/, '') + '月' + Number(day.slice(8)) + '日'
}
export function minutesLabel(value: number) {
  const minutes = value % 60
  if (!value || value < 60) return value + ' 分钟'
  return Math.floor(value / 60) + ' 小时' + (minutes ? ' ' + minutes + ' 分钟' : '')
}
export function useJournal() {
  const app = useApp()
  const today = localInput(new Date(), app.me?.timezone).slice(0, 10)
  const entries = shallowRef<Entry[]>([])
  const loading = ref(true)
  const error = ref('')
  const controller = new AbortController()
  async function load() {
    loading.value = true
    error.value = ''
    try {
      const rows: Entry[] = []
      let after = ''
      do {
        const data = await api<Page>('/me/life?after=' + encodeURIComponent(after), {
          signal: controller.signal,
        })
        rows.push(...data.items)
        after = data.after || ''
      } while (after)
      // Group by local visit date, preserving chronological order within that date.
      entries.value = rows.sort(
        (a, b) => dayOf(b).localeCompare(dayOf(a)) || Date.parse(b.occurred_at) - Date.parse(a.occurred_at),
      )
    } catch (e) {
      if (!controller.signal.aborted) error.value = (e as Error).message
    } finally {
      loading.value = false
    }
  }
  onMounted(load)
  onBeforeUnmount(() => controller.abort())
  return { today, entries, loading, error, load }
}

export function spotsOf(items: Entry[]) {
  const byId = new Map<string, Spot>()
  for (const item of items) {
    const place = item.place
    if (!place) continue
    let spot = byId.get(place.id)
    if (!spot) {
      spot = { ...place, entries: [], minutes: 0, days: 0 }
      byId.set(place.id, spot)
    }
    if (!spot.entries.length || dayOf(spot.entries[spot.entries.length - 1]) !== dayOf(item)) spot.days++
    spot.entries.push(item)
    spot.minutes += item.duration_minutes ?? 0
  }
  return [...byId.values()]
}

export function topByFrequency(labels: string[]) {
  const counts = new Map<string, number>()
  for (const label of labels) counts.set(label, (counts.get(label) || 0) + 1)
  return [...counts.entries()].sort((a, b) => b[1] - a[1])
}

export function newPlaceIds(journal: Entry[], range: Period) {
  const ids = new Set<string>()
  for (const item of journal) {
    if (!item.place || dayOf(item) > range.until) continue
    if (dayOf(item) < range.since) ids.delete(item.place.id)
    else ids.add(item.place.id)
  }
  return ids
}
