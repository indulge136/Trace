<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { MapPin, Navigation, Pause, Play, LockKeyhole } from 'lucide-vue-next'
import PlacePicker from '@/components/PlacePicker.vue'
import { api, requestKey } from '@/api/client'
import { useApp } from '@/store'
import type { Place, FeedRecord } from '@/types'

interface Reading {
  lat: number
  lon: number
  time: number
}
interface Stop extends Reading {
  id: string
  last: number
  name: string
  body: string
  place: Place | null
  editing: boolean
}
const app = useApp()
const active = ref(false),
  paused = ref(false),
  busy = ref(false),
  hint = ref(''),
  error = ref('')
const stops = ref<Stop[]>([]),
  saved = ref<FeedRecord[]>([])
const status = computed(() => (paused.value ? '采样已中断' : active.value ? '正在记录停留' : '行程定位'))
const minute = 60_000
let started = 0,
  timer = 0,
  generation = 0
let anchor: Reading | undefined,
  last = 0,
  current: string | undefined
let permission: PermissionStatus | undefined
const time = (ms: number) =>
  new Date(ms).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
function distance(a: Reading, b: Reading) {
  const d = Math.PI / 180
  const h =
    Math.sin(((a.lat - b.lat) * d) / 2) ** 2 +
    Math.cos(a.lat * d) * Math.cos(b.lat * d) * Math.sin(((a.lon - b.lon) * d) / 2) ** 2
  return 12_742_000 * Math.asin(Math.min(1, Math.sqrt(h)))
}
function interrupt() {
  generation++
  window.clearInterval(timer)
  anchor = undefined
  last = 0
  current = undefined
  paused.value = active.value
  hint.value = '继续后将从新的停留片段开始。'
}
function stop() {
  interrupt()
  started = 0
  active.value = paused.value = false
  stops.value = []
  keys.clear()
  hint.value = ''
  if (permission) permission.onchange = null
}
function revoke() {
  stop()
  error.value = '定位权限已关闭，未保留的停留点已清除。'
}
function sample(position: GeolocationPosition) {
  const { accuracy, latitude: lat, longitude: lon } = position.coords
  if (accuracy > 100) {
    hint.value = '定位精度不足，正在等待更准确的位置。'
    return
  }
  const reading = { lat, lon, time: position.timestamp }
  if (!anchor || reading.time - last > 2 * minute || distance(reading, anchor) > 100) {
    anchor = reading
    current = undefined
  }
  last = reading.time
  const minutes = Math.floor((last - anchor.time) / minute)
  hint.value = '在当前范围已停留约 ' + minutes + ' 分钟'
  if (minutes < 15) return
  if (!current) {
    current = requestKey()
    stops.value.unshift({
      ...anchor,
      id: current,
      last,
      name: time(anchor.time) + ' 的停留点',
      body: '',
      place: null,
      editing: false,
    })
  }
  const candidate = stops.value.find((s) => s.id === current)
  if (candidate && !candidate.editing && !busy.value && !keys.has(candidate.id)) candidate.last = last
}
function read() {
  if (Date.now() - started >= 12 * 60 * minute) {
    stop()
    hint.value = '本次行程已满 12 小时，采样已结束。'
    return
  }
  if (document.hidden) {
    interrupt()
    return
  }
  const token = generation
  navigator.geolocation.getCurrentPosition(
    (result) => {
      if (token === generation) sample(result)
    },
    (e) => {
      if (token !== generation) return
      if (e.code === 1) revoke()
      else hint.value = '暂时没有定位信号，一分钟后重试。'
    },
    { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 },
  )
}
async function start() {
  error.value = ''
  if (!window.isSecureContext || !navigator.geolocation) {
    error.value = '此浏览器无法定位，请使用安全连接，或手动记录。'
    return
  }
  if (!started) started = Date.now()
  active.value = true
  paused.value = false
  hint.value = '正在获取位置…'
  const token = ++generation
  timer = window.setInterval(read, minute)
  read()
  try {
    const state = await navigator.permissions?.query({ name: 'geolocation' })
    if (token === generation && state) {
      permission = state
      state.onchange = () => {
        if (state.state === 'denied') revoke()
      }
    }
  } catch {
    /* Some browsers only signal permission failures through getCurrentPosition. */
  }
}
function discard(id: string) {
  keys.delete(id)
  stops.value = stops.value.filter((x) => x.id !== id)
}
const keys = new Map<string, { body: string; key: string }>()
async function save(s: Stop) {
  if (busy.value) return
  error.value = ''
  const name = s.place?.name || s.name.trim()
  if (!name) {
    error.value = '请填写地点名称'
    return
  }
  busy.value = true
  try {
    const body = JSON.stringify({
      name,
      location_id: s.place?.id,
      lat: s.lat,
      lon: s.lon,
      body: s.body,
      arrived_at: new Date(s.time).toISOString(),
      departed_at: new Date(s.last).toISOString(),
      timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    })
    if (keys.get(s.id)?.body !== body) keys.set(s.id, { body, key: requestKey() })
    const record = await api<FeedRecord>('/records/stops', {
      method: 'POST',
      headers: { 'Idempotency-Key': keys.get(s.id)!.key },
      body,
    })
    saved.value.unshift(record)
    discard(s.id)
    app.toast('已保存为私密足迹')
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
async function confirmEnd() {
  return !stops.value.length || (await app.confirm('结束行程并清除未保留的停留点？'))
}
function visibility() {
  if (active.value && document.hidden) interrupt()
}
onBeforeRouteLeave(() => !busy.value && confirmEnd())
onMounted(() => document.addEventListener('visibilitychange', visibility))
onBeforeUnmount(() => {
  stop()
  document.removeEventListener('visibilitychange', visibility)
})
</script>
<template>
  <section class="page stack journey">
    <div class="between">
      <h1>本次行程</h1>
      <RouterLink class="btn sm" to="/me/records">我的足迹</RouterLink>
    </div>
    <section class="card stack tracker" :class="{ tracking: active && !paused }">
      <h2><Navigation :size="26" /> {{ status }}</h2>
      <p v-if="!active" class="muted">
        开启后请保持此页在前台。若在 100 米范围停留 15 分钟，会在这里列出可保留的地点。切换应用会暂停定位。
      </p>
      <p v-if="hint" role="status">{{ hint }}</p>
      <p class="small muted">
        <LockKeyhole :size="15" /> 确认保留后才会上传。结束、退出、撤销授权或满 12 小时后清除其余采样。
      </p>
      <div class="row wrap">
        <button v-if="!active || paused" class="btn primary" @click="start">
          <Play :size="17" />{{ paused ? '继续定位' : '开启本次行程' }}
        </button>
        <button v-else class="btn" @click="interrupt"><Pause :size="17" />暂停</button>
        <button
          v-if="active"
          class="btn"
          :disabled="busy"
          @click="
            confirmEnd().then((ok) => {
              if (ok) stop()
            })
          "
        >
          结束行程
        </button>
        <RouterLink v-else class="btn" to="/record">手动记录</RouterLink>
      </div>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
    </section>
    <article v-for="s in stops" :key="s.id" class="card stack">
      <h3><MapPin :size="18" /> {{ s.place?.name || s.name }} · {{ time(s.time) }}–{{ time(s.last) }}</h3>
      <small class="muted">纬度 {{ s.lat.toFixed(5) }}　经度 {{ s.lon.toFixed(5) }}</small>
      <template v-if="s.editing">
        <PlacePicker v-model="s.place" placeholder="选择已有地点（选填）" />
        <label v-if="!s.place" class="field">私人地点名称<input v-model="s.name" maxlength="100" /></label>
        <textarea v-model="s.body" maxlength="3000" placeholder="写点什么，留空则记录停留时长" />
      </template>
      <div class="row wrap">
        <button class="btn primary" :disabled="busy" @click="save(s)">仅自己保留</button>
        <button class="btn" :disabled="busy" @click="s.editing = !s.editing">
          {{ s.editing ? '收起' : '编辑' }}
        </button>
        <button class="btn" :disabled="busy" @click="discard(s.id)">忽略</button>
      </div>
    </article>
    <RouterLink v-for="item in saved" :key="item.id" class="card between" :to="'/records/' + item.id"
      >{{ item.place?.name }} · 已保留 <span>查看足迹 →</span></RouterLink
    >
  </section>
</template>
<style scoped>
.journey {
  max-width: 720px;
}
.tracker {
  background: linear-gradient(155deg, var(--soft), var(--surface) 65%);
}
.tracker h2 {
  display: flex;
  align-items: center;
  gap: 16px;
  margin: 5px 0 3px 6px;
}
.tracker h2 svg {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  padding: 12px;
  color: var(--brand);
  background: white;
  box-shadow: 0 0 0 7px #33aa5d15;
}
.tracking h2 svg {
  color: white;
  background: var(--brand);
  box-shadow:
    0 0 0 5px #33aa5d2b,
    0 0 0 10px #33aa5d15;
}
.tracker [role='status'] {
  color: var(--brand-strong);
  font-weight: 600;
}
.journey article small {
  font-variant-numeric: tabular-nums;
}
.journey a.card span,
.journey h3 svg {
  color: var(--brand);
}
</style>
