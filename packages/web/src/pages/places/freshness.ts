import { onMounted, onUnmounted, ref } from 'vue'
import { serverNow } from '@/api/client'

const clock = ref(serverNow())
let viewers = 0
let timer = 0
function tick() {
  clock.value = serverNow()
}

// A feed with many cards needs only one clock. Actual access is enforced by the API.
export function useMomentClock() {
  onMounted(() => {
    if (viewers++ === 0) {
      tick()
      timer = window.setInterval(tick, 30000)
      document.addEventListener('visibilitychange', tick)
    }
  })
  onUnmounted(() => {
    if (--viewers === 0) {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', tick)
    }
  })
  return clock
}

export function freshLabel(published: string | null | undefined, now: number) {
  if (!published) return ''
  const minutes = Math.max(0, Math.floor((now - Date.parse(published)) / 60000))
  if (minutes < 10) return '刚刚发布'
  if (minutes < 60) return '约' + Math.floor(minutes / 10) * 10 + '分钟前'
  if (minutes < 1440) return Math.floor(minutes / 60) + ' 小时前'
  return ''
}

export function countdown(expires: string | null | undefined, now: number) {
  if (!expires) return ''
  const minutes = Math.ceil((Date.parse(expires) - now) / 60000)
  if (!Number.isFinite(minutes) || minutes <= 0) return ''
  if (minutes < 60) return '剩 ' + minutes + ' 分钟'
  return '剩 ' + Math.floor(minutes / 60) + ' 小时'
}

const key = (user?: string) => 'trace:read:' + (user || 'guest')
export function readHistory(user?: string): Map<string, number> {
  try {
    return new Map(JSON.parse(localStorage.getItem(key(user)) || '[]'))
  } catch {
    return new Map()
  }
}

export function markRead(user: string | undefined, id: string, version: number) {
  const history = readHistory(user)
  history.delete(id)
  history.set(id, version)
  try {
    localStorage.setItem(key(user), JSON.stringify([...history].slice(-600)))
  } catch {
    // Reading a post still works in private browsing with storage disabled.
  }
  return history
}
