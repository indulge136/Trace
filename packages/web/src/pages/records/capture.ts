import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { api, requestKey } from '@/api/client'
import { localZone } from '@/time'
import type { FeedRecord, Place } from '@/types'

export interface Position {
  lat: number
  lon: number
}
export interface Reading extends Position {
  time: number
}
export interface Stop extends Reading {
  id: string
  last: number
  minutes: number
  name: string
  body: string
  place: Place | null
  zone: string
}
export interface Track {
  id: string
  start: number
  segments: Reading[][]
}
export interface Reminder {
  id: string
  time: string
  weekdays: number[]
  enabled: boolean
}
export type Tracking = 'visit' | 'focus'
export const minute = 60_000
export const clock = (ms: number) =>
  new Date(ms).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
export const dateLabel = (ms: number) =>
  new Date(ms).toLocaleDateString('zh-CN', { month: 'short', day: 'numeric' })
export function distance(a: Position, b: Position) {
  const d = Math.PI / 180
  const h =
    Math.sin(((a.lat - b.lat) * d) / 2) ** 2 +
    Math.cos(a.lat * d) * Math.cos(b.lat * d) * Math.sin(((a.lon - b.lon) * d) / 2) ** 2
  return 12_742_000 * Math.asin(Math.min(1, Math.sqrt(h)))
}

export async function savePrivate(body: object, key: string, path = '/records/stops') {
  return api<FeedRecord>(path, {
    method: 'POST',
    headers: { 'Idempotency-Key': key },
    body: JSON.stringify(body),
  })
}

// Only explicit actions start geolocation. Unconfirmed samples stay on this device.
export const useCapture = defineStore('capture', () => {
  const owner = ref('')
  const reminders = ref<Reminder[]>([])
  const stops = ref<Stop[]>([])
  const tracks = ref<Track[]>([])
  const active = ref<Tracking>()
  const paused = ref(false)
  const deadline = ref(0)
  const currentTrack = ref('')
  const hint = ref('')
  const error = ref('')
  const storageError = ref('')
  const running = computed(() => !!active.value && !paused.value)
  let timer = 0,
    generation = 0,
    threshold = 15
  let anchor: Reading | undefined,
    last = 0,
    candidate = '',
    newSegment = true
  let permission: PermissionStatus | undefined

  function prefix() {
    return 'trace:capture:1:' + owner.value + ':'
  }
  function persist(name: string, data: unknown) {
    if (!owner.value) return
    try {
      if (data === null) localStorage.removeItem(prefix() + name)
      else localStorage.setItem(prefix() + name, JSON.stringify(data))
      storageError.value = ''
    } catch {
      storageError.value = '浏览器存储不可用或已满，本次变更可能无法留到下次打开。'
    }
  }
  function restore() {
    if (!owner.value) return
    const keys = prefix()
    try {
      reminders.value = JSON.parse(localStorage.getItem(keys + 'reminders') || '[]')
      stops.value = JSON.parse(localStorage.getItem(keys + 'stops') || '[]')
      const history: Track[] = []
      for (let i = 0; i < localStorage.length; i++) {
        const key = localStorage.key(i)
        if (key?.startsWith(keys + 'track:')) {
          const track = JSON.parse(localStorage.getItem(key) || 'null') as Track | null
          if (track?.segments?.length) history.push(track)
        }
      }
      if (active.value === 'focus') {
        const live = tracks.value.find((t) => t.id === currentTrack.value)
        if (live && !history.some((t) => t.id === live.id)) history.push(live)
      }
      tracks.value = history.sort((a, b) => b.start - a.start)
    } catch {
      storageError.value = '无法读取本机记录，请检查浏览器存储权限。'
    }
  }
  function setOwner(id: string) {
    if (id === owner.value) return
    finish()
    owner.value = id
    currentTrack.value = ''
    reminders.value = []
    stops.value = []
    tracks.value = []
    storageError.value = ''
    error.value = ''
    restore()
  }
  function updateReminders(next: Reminder[]) {
    reminders.value = next.sort((a, b) => a.time.localeCompare(b.time))
    persist('reminders', reminders.value)
  }
  function removeTrack(id: string) {
    if (id === currentTrack.value && active.value === 'focus') return
    tracks.value = tracks.value.filter((track) => track.id !== id)
    persist('track:' + id, null)
  }
  function replaceStops(ids: string[], replacement?: Stop) {
    const items = stops.value.filter((s) => !ids.includes(s.id))
    if (replacement) items.push(replacement)
    stops.value = items.sort((a, b) => b.time - a.time)
    persist('stops', stops.value)
  }
  function storeVisit(point: Reading) {
    if (!anchor || point.time - last > 2 * minute || distance(point, anchor) > 100) {
      anchor = point
      candidate = ''
    }
    last = point.time
    const minutes = Math.floor((last - anchor.time) / minute)
    hint.value = '已在当前范围停留约 ' + minutes + ' 分钟'
    if (minutes < threshold) return
    if (!candidate) {
      candidate = requestKey()
      replaceStops([], {
        ...anchor,
        id: candidate,
        last,
        minutes,
        zone: localZone,
        name: clock(anchor.time) + ' 的停留点',
        body: '',
        place: null,
      })
      return
    }
    const stop = stops.value.find((s) => s.id === candidate)
    // An ignored or confirmed stay should not reappear before moving away.
    if (stop && stop.minutes !== minutes) replaceStops([stop.id], { ...stop, last, minutes })
  }
  function storeTrack(point: Reading, accuracy: number) {
    const track = tracks.value.find((t) => t.id === currentTrack.value)
    if (!track) return
    const points = track.segments.at(-1)
    const previous = points?.at(-1)
    if (!points || !previous || newSegment || point.time - previous.time > 2 * minute) {
      track.segments.push([point])
      newSegment = false
    } else if (
      distance(previous, point) >= Math.max(8, Math.min(accuracy, 30)) ||
      point.time - previous.time >= minute
    ) {
      points.push(point)
    } else return
    persist('track:' + track.id, track)
    hint.value = '最近采样 ' + clock(point.time) + ' · 精度约 ' + Math.round(accuracy) + ' 米'
  }
  function pause() {
    generation++
    window.clearInterval(timer)
    if (permission) permission.onchange = null
    permission = undefined
    anchor = undefined
    newSegment = true
    paused.value = !!active.value
    hint.value = '已暂停，继续后将开始新的片段。'
  }
  function finish(reason = '') {
    pause()
    active.value = undefined
    paused.value = false
    deadline.value = 0
    tracks.value = tracks.value.filter((t) => t.segments.length)
    hint.value = reason
  }
  function checkTime() {
    if (active.value && Date.now() >= deadline.value) finish('已到结束时间，定位已停止。')
  }
  function revoke() {
    finish()
    error.value = '已停止定位。请在浏览器中允许位置权限，或选择随手记。'
  }
  function read() {
    checkTime()
    if (!running.value) return
    if (document.hidden) return pause()
    const token = generation
    const focus = active.value === 'focus'
    navigator.geolocation.getCurrentPosition(
      (position) => {
        checkTime()
        if (token !== generation || document.hidden) return
        const { accuracy, latitude: lat, longitude: lon } = position.coords
        if (accuracy > 100) {
          hint.value = '精度不足，正在等待更准确的位置。'
          return
        }
        const point = { lat, lon, time: position.timestamp }
        if (focus) storeTrack(point, accuracy)
        else storeVisit(point)
      },
      (e) => {
        if (token !== generation) return
        if (e.code === 1) revoke()
        else hint.value = '暂时没有定位信号，将自动重试。'
      },
      { enableHighAccuracy: focus, timeout: focus ? 9500 : 15000, maximumAge: 0 },
    )
  }
  async function start(kind: Tracking, end: number, minutes = 15) {
    if (!owner.value || running.value || (active.value && active.value !== kind)) return
    error.value = ''
    if (!window.isSecureContext || !navigator.geolocation) {
      error.value = '请使用支持定位的安全连接，或选择随手记。'
      return
    }
    if (!active.value) {
      if (!Number.isFinite(end) || end <= Date.now()) {
        error.value = '请将结束时间设在当前时间之后。'
        return
      }
      active.value = kind
      deadline.value = end
      threshold = minutes
      if (kind === 'focus') {
        currentTrack.value = requestKey()
        tracks.value.unshift({ id: currentTrack.value, start: Date.now(), segments: [] })
      }
    }
    paused.value = false
    hint.value = '正在获取位置…'
    const token = ++generation
    timer = window.setInterval(read, kind === 'focus' ? 10_000 : minute)
    read()
    try {
      const state = await navigator.permissions?.query({ name: 'geolocation' })
      if (state && token === generation) {
        permission = state
        state.onchange = () => {
          if (state.state === 'denied') revoke()
        }
      }
    } catch {
      /* Some browsers only signal permission failure through the location callback. */
    }
  }
  return {
    owner,
    reminders,
    stops,
    tracks,
    active,
    running,
    paused,
    currentTrack,
    deadline,
    hint,
    error,
    storageError,
    setOwner,
    prefix,
    restore,
    updateReminders,
    removeTrack,
    replaceStops,
    start,
    pause,
    finish,
    checkTime,
  }
})
