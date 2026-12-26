<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { BellRing, Pause, MapPin, Images, Navigation } from 'lucide-vue-next'
import { useApp } from '@/store'
import { localInput } from '@/time'
import { useCapture } from './capture'

const app = useApp()
const capture = useCapture()
const route = useRoute()
const prompt = ref('')
let timer = 0
let lastAlert = ''
let notification: Notification | undefined
function dismiss() {
  prompt.value = ''
  notification?.close()
  notification = undefined
}
function check() {
  capture.checkTime()
  if (!capture.owner || !capture.reminders.length) return
  const now = new Date()
  const stamp = localInput(now)
  const time = stamp.slice(11)
  if (
    lastAlert === stamp ||
    !capture.reminders.some((r) => r.enabled && r.weekdays.includes(now.getDay()) && r.time === time)
  )
    return
  lastAlert = stamp
  let system = false
  try {
    const key = capture.prefix() + 'lastAlert'
    if (localStorage.getItem(key) === stamp) return
    localStorage.setItem(key, stamp)
    system = localStorage.getItem(capture.prefix() + 'notify') === 'yes'
  } catch {
    /* In-app reminders still work in memory. */
  }
  dismiss()
  prompt.value = time
  if (system && document.hidden && window.Notification?.permission === 'granted') {
    try {
      notification = new Notification('Trace · 记录提醒', {
        body: '今天有什么想留住的？',
        tag: 'trace-reminder',
      })
      notification.onclick = () => window.focus()
    } catch {
      /* Mobile browsers may only allow notifications from a service worker. */
    }
  }
}
function schedule() {
  window.clearTimeout(timer)
  check()
  if (capture.active || capture.reminders.some((r) => r.enabled)) {
    timer = window.setTimeout(schedule, 60_000 - (Date.now() % 60_000) + 50)
  }
}
function visibility() {
  if (document.hidden && capture.running) capture.pause()
  if (!document.hidden) schedule()
}
function update(event: StorageEvent) {
  if (event.key?.startsWith(capture.prefix()) && !event.key.endsWith(':lastAlert')) capture.restore()
}
watch(
  () => app.me?.id,
  (id) => {
    dismiss()
    lastAlert = ''
    capture.setOwner(id || '')
  },
  { immediate: true, flush: 'sync' },
)
watch([() => capture.reminders, () => capture.active], schedule)
onMounted(() => {
  document.addEventListener('visibilitychange', visibility)
  window.addEventListener('storage', update)
  schedule()
})
onBeforeUnmount(() => {
  window.clearTimeout(timer)
  document.removeEventListener('visibilitychange', visibility)
  window.removeEventListener('storage', update)
  dismiss()
  capture.finish()
})
</script>
<template>
  <aside v-if="prompt" class="capture-banner card" aria-label="记录提醒" role="status">
    <strong class="row"><BellRing :size="18" /> {{ prompt }} · 今天有什么想留住的？</strong>
    <div class="row wrap">
      <RouterLink to="/record" class="btn primary" @click="dismiss"><MapPin :size="16" />记此刻</RouterLink>
      <RouterLink to="/me/journey?mode=photos" class="btn" @click="dismiss"
        ><Images :size="16" />整理照片</RouterLink
      >
      <button @click="dismiss">忽略</button>
    </div>
  </aside>
  <RouterLink
    v-else-if="capture.active && route.path !== '/me/journey'"
    class="capture-pill row"
    :to="{ path: '/me/journey', query: { mode: capture.active } }"
  >
    <component :is="capture.paused ? Pause : Navigation" :size="15" />
    {{ capture.paused ? '行程已暂停' : capture.active === 'visit' ? '到访记录中' : '行程记录中' }}
  </RouterLink>
</template>
<style scoped>
.capture-banner,
.capture-pill {
  position: fixed;
  z-index: 1200;
  inset-inline-end: 16px;
  animation: capture-in 0.22s ease-out;
}
.capture-banner {
  top: calc(var(--mobile-top, 0px) + 12px);
  box-shadow: 0 10px 42px #092b1830;
  width: min(354px, calc(100vw - 32px));
  padding: 15px;
  display: grid;
  gap: 12px;
}
.capture-banner strong {
  color: var(--brand-strong);
}
.capture-banner button {
  min-height: 44px;
  min-width: 44px;
  color: var(--muted);
  margin-inline-start: auto;
}
.capture-banner .btn {
  padding-inline: 11px;
  gap: 5px;
}
.capture-pill {
  bottom: calc(var(--mobile-bottom, 0px) + env(safe-area-inset-bottom) + 18px);
  padding: 9px 15px;
  background: var(--brand-strong);
  color: var(--surface);
  min-height: 44px;
  border-radius: 30px;
  font-size: 13px;
  box-shadow: 0 3px 12px #0c492d28;
}
:global(.app-frame:has(.capture-pill) .editor) {
  padding-bottom: 92px;
}
@keyframes capture-in {
  from {
    transform: translateY(-8px);
    opacity: 0.3;
  }
}
</style>
