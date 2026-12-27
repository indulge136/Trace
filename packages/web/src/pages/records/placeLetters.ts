import { computed, onBeforeUnmount, ref, watch } from 'vue'
import type { components } from '../../../../contracts/schema'
import { api, serverNow } from '@/api/client'
import { hasExpired, useExpiry } from './expiry'

type Envelope = components['schemas']['Envelope']

export function scheduleUnlock(rows: Envelope[], refresh: () => void) {
  let earliest = Infinity
  for (const row of rows) {
    if (!row.ready && row.unlock_at) earliest = Math.min(earliest, Date.parse(row.unlock_at))
  }
  if (!Number.isFinite(earliest)) return 0
  return window.setTimeout(refresh, Math.min(86400000, Math.max(1000, earliest - serverNow() + 200)))
}

// Letter hints belong to the viewer, even when shown beside a public place.
export function usePlaceLetters(placeId: () => string | undefined) {
  const rows = ref<Envelope[]>([])
  let revision = 0
  let timer = 0
  const unread = computed(() => rows.value.filter((c) => c.ready))
  const hint = computed(() => {
    if (unread.value.length === 1) return '有一封信可以拆开'
    if (unread.value.length) return '有 ' + unread.value.length + ' 封信可以拆开'
    if (rows.value.some((c) => c.sender && !c.accepted_at)) return '有好友来信待收下'
    if (rows.value.some((c) => !c.unlock_at)) return '下次在这里记足迹就能拆信'
    return ''
  })
  useExpiry(
    () => rows.value,
    () => {
      rows.value = rows.value.filter((c) => !hasExpired(c))
    },
  )
  async function refresh() {
    const id = placeId()
    const request = ++revision
    clearTimeout(timer)
    if (!id) return
    try {
      const result = await api<Envelope[]>('/me/capsules?place_id=' + encodeURIComponent(id))
      if (request !== revision) return
      rows.value = result.filter((c) => !c.opened_at && !hasExpired(c))
      timer = scheduleUnlock(rows.value, refresh)
    } catch {
      if (request === revision) rows.value = []
    }
  }
  watch(
    placeId,
    () => {
      rows.value = []
      refresh()
    },
    { immediate: true },
  )
  window.addEventListener('focus', refresh)
  onBeforeUnmount(() => {
    revision++
    clearTimeout(timer)
    window.removeEventListener('focus', refresh)
  })
  return { hint, unread }
}
