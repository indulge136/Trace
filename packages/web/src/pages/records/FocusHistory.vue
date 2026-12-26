<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Check, ChevronRight, MapPin, Trash2 } from 'lucide-vue-next'
import { useApp } from '@/store'
import GeoMap from '@/components/GeoMap.vue'
import { localZone } from '@/time'
import { clock, dateLabel, distance, savePrivate, useCapture } from './capture'

const app = useApp()
const capture = useCapture()
const selected = ref('')
const frame = ref(-1)
const busy = ref(false)
const error = ref('')
const saved = ref<Record<string, string>>({})
const track = computed(() => capture.tracks.find((t) => t.id === selected.value) || capture.tracks[0])
const points = computed(() => track.value?.segments.flat() || [])
const index = computed(() =>
  frame.value < 0 ? points.value.length - 1 : Math.min(frame.value, points.value.length - 1),
)
const point = computed(() => points.value[index.value])
const key = computed(() => track.value?.id + '-' + point.value?.time)
const symbol = computed(() => {
  if (index.value === 0) return '起'
  if (index.value < points.value.length - 1) return '途'
  return capture.active === 'focus' && track.value.id === capture.currentTrack ? '现' : '终'
})
const pins = computed(() =>
  point.value
    ? [
        {
          id: 'cursor',
          name: clock(point.value.time),
          symbol: symbol.value,
          lat: point.value.lat,
          lon: point.value.lon,
        },
      ]
    : [],
)
const lines = computed(
  () =>
    track.value?.segments.map((leg) => ({
      planned: false,
      points: leg.map((p) => [p.lat, p.lon] as [number, number]),
    })) || [],
)
const length = computed(() => {
  let meters = 0
  for (const leg of track.value?.segments || []) {
    for (let i = 1; i < leg.length; i++) meters += distance(leg[i], leg[i - 1])
  }
  return meters < 1000 ? Math.round(meters) + ' 米' : (meters / 1000).toFixed(2) + ' 公里'
})
watch(
  () => capture.currentTrack,
  (id) => {
    if (id) selected.value = id
  },
)
watch(
  () => track.value?.id,
  () => {
    frame.value = -1
    error.value = ''
  },
)
async function remove() {
  const id = track.value.id
  if (!(await app.confirm('删除本机的这条行程轨迹？已保留的足迹仍可在我的地图查看。'))) return
  capture.removeTrack(id)
}
async function save() {
  if (busy.value || !point.value) return
  busy.value = true
  error.value = ''
  try {
    const id = key.value
    const p = point.value
    const at = new Date(p.time).toISOString()
    const record = await savePrivate(
      {
        lat: p.lat,
        lon: p.lon,
        arrived_at: at,
        departed_at: at,
        timezone: localZone,
        name: clock(p.time) + ' 的途经点',
      },
      id,
    )
    saved.value[id] = record.id
    app.toast('途经点已存入私人足迹')
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <section v-if="track" class="card stack history">
    <header class="between">
      <h3>本机行程</h3>
      <button
        v-if="capture.active !== 'focus' || track.id !== capture.currentTrack"
        class="icon-btn"
        aria-label="删除本机行程"
        :disabled="busy"
        @click="remove"
      >
        <Trash2 :size="18" />
      </button>
    </header>
    <select
      v-if="capture.tracks.length > 1"
      :value="track.id"
      aria-label="查看历史行程"
      @change="selected = ($event.target as HTMLSelectElement).value"
    >
      <option v-for="trip in capture.tracks" :key="trip.id" :value="trip.id">
        {{ dateLabel(trip.start) }} · {{ clock(trip.start) }} 出发
      </option>
    </select>
    <template v-if="point">
      <p class="small muted">
        {{ dateLabel(track.start) }} {{ clock(track.start) }}–{{ clock(points.at(-1)!.time) }} · 约
        {{ length }} · {{ points.length }} 次采样
      </p>
      <div class="track-map"><GeoMap :points="pins" :album-lines="lines" /></div>
      <div class="between controls">
        <strong>{{ clock(point.time) }}</strong>
        <input
          v-if="points.length > 1"
          aria-label="回看行程"
          type="range"
          min="0"
          :max="points.length - 1"
          :value="index"
          @input="frame = ($event.target as HTMLInputElement).valueAsNumber"
        />
        <button
          v-if="frame >= 0 && capture.active === 'focus' && track.id === capture.currentTrack"
          @click="frame = -1"
        >
          最新
        </button>
      </div>
      <RouterLink v-if="saved[key]" class="btn" :to="'/records/' + saved[key]"
        ><Check :size="17" />已保留 · 查看足迹<ChevronRight :size="16"
      /></RouterLink>
      <button v-else class="btn" :disabled="busy" @click="save">
        <MapPin :size="17" />{{ busy ? '正在保留…' : '将这一点存为私密足迹' }}
      </button>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
    </template>
    <p class="muted small" v-else>等待第一个有效定位点…</p>
  </section>
</template>
<style scoped>
.history {
  gap: 10px;
}
.track-map {
  height: clamp(220px, 32dvh, 330px);
  overflow: hidden;
  border-radius: 15px;
}
.controls {
  font-variant-numeric: tabular-nums;
}
.controls input {
  min-width: 0;
  flex: 1;
  accent-color: var(--brand);
  height: 44px;
  cursor: pointer;
}
.controls button {
  color: var(--brand);
  min-height: 44px;
}
.history .icon-btn {
  color: var(--muted);
  width: 44px;
  height: 44px;
}
</style>
