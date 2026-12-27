import { watch } from 'vue'
import { serverNow } from '@/api/client'

interface TimedShare {
  expires_at?: string | null
  expired?: boolean
}

export function hasExpired(item: TimedShare) {
  return !!item.expires_at && !item.expired && Date.parse(item.expires_at) <= serverNow()
}

// The server enforces every read. Also clear already rendered content at the deadline,
// including when a background tab is resumed after its timers were suspended.
export function useExpiry(source: () => TimedShare[], onExpire: () => void, onResume?: () => void) {
  watch(
    () =>
      source().reduce((earliest, row) => {
        if (row.expired || !row.expires_at) return earliest
        const at = Date.parse(row.expires_at)
        return at < earliest ? at : earliest
      }, Infinity),
    (deadline, _, cleanup) => {
      if (!Number.isFinite(deadline)) return
      let timer = 0
      function clear() {
        clearTimeout(timer)
        document.removeEventListener('visibilitychange', check)
        if (onResume) window.removeEventListener('focus', onResume)
      }
      function check() {
        clearTimeout(timer)
        const remaining = deadline - serverNow()
        if (remaining > 0) timer = window.setTimeout(check, Math.min(remaining, 2_147_483_647))
        else {
          clear()
          onExpire()
        }
      }
      cleanup(clear)
      document.addEventListener('visibilitychange', check)
      if (onResume) window.addEventListener('focus', onResume)
      check()
    },
    { immediate: true },
  )
}
