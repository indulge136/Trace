<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ChevronRight, MapPin, Route, RotateCcw } from 'lucide-vue-next'
import { mediaUrl } from '@/api/client'
import { minutes, modes, routeLeg, type Leg, type Mode, type Point } from '@/api/maps'
import { useApp } from '@/store'
import GeoMap from '@/components/GeoMap.vue'
import { postDistance } from '../places/shared'
import type { Origins, Site } from './meeting'

const props = defineProps<{ origins: Origins; destination?: Site }>()
const emit = defineEmits<{ select: [] }>()
const app = useApp()
const travel = ref<[Mode, Mode]>(['walking', 'walking'])
const routes = ref<Leg[]>()
const pending = ref(false)
const message = ref('')
let revision = 0
function clear() {
  revision++
  routes.value = undefined
  message.value = ''
  pending.value = false
}
watch([() => props.origins, () => props.destination?.id, () => travel.value[0], () => travel.value[1]], clear)
async function compare() {
  const target = props.destination
  if (!target || pending.value) return
  const id = ++revision
  message.value = ''
  pending.value = true
  try {
    const legs = await Promise.all(props.origins.map((start, i) => routeLeg(start, target, travel.value[i])))
    if (id !== revision) return
    if (legs.some((leg) => leg.path.length < 2)) throw new Error('暂时无法规划两段路线')
    routes.value = legs
  } catch (error) {
    if (id === revision) message.value = (error as Error).message
  } finally {
    if (id === revision) pending.value = false
  }
}
function coords(place: Point): [number, number] {
  const reference = props.origins[0].lon
  return [place.lat, place.lon + 360 * Math.round((reference - place.lon) / 360)]
}
const destinationPin = computed(() => {
  const stop = props.destination
  if (!stop) return []
  const [lat, lon] = coords(stop)
  return [
    {
      id: stop.id,
      name: stop.name,
      lat,
      lon,
      photo: stop.photo ? mediaUrl(stop.photo, true) : undefined,
      symbol: '见',
    },
  ]
})
const approaches = computed(() =>
  props.origins.map((start, i) => {
    const from = i === 0 ? ('A' as const) : ('B' as const)
    const leg = routes.value?.[i]
    if (leg) return { points: leg.path, planned: false, from }
    const points = [coords(start)]
    if (props.destination) points.push(coords(props.destination))
    return { points, planned: true, from }
  }),
)
</script>
<template>
  <div class="roadbook">
    <div class="meeting-map">
      <GeoMap
        instant-zoom
        :points="destinationPin"
        :album-lines="approaches"
        :active="destination?.id"
        @select="emit('select')"
      />
      <button v-if="destination" class="compact-name" type="button" @click="emit('select')">
        <MapPin :size="14" /><span>{{ destination.name }}</span
        ><ChevronRight :size="14" />
      </button>
    </div>
    <details v-if="app.config.amap_services && destination" class="routing">
      <summary><Route :size="16" /> 比一比实际路线</summary>
      <div class="modes">
        <label v-for="(letter, i) in ['A', 'B']" :key="letter">
          <b>{{ letter }}</b>
          <select v-model="travel[i]" :aria-label="letter + ' 的出行方式'">
            <option v-for="(name, key) in modes" :key="key" :value="key">{{ name }}</option>
          </select>
        </label>
        <button v-if="routes" class="btn sm" type="button" @click="clear">
          <RotateCcw :size="14" /> 收起路线
        </button>
        <button v-else type="button" class="btn sm" :disabled="pending" @click="compare">
          {{ pending ? '规划中…' : '高德规划' }}
        </button>
      </div>
      <div v-if="routes" class="totals" role="status">
        <span v-for="(leg, i) in routes" :key="i"
          >{{ i === 0 ? 'A' : 'B' }} · {{ postDistance(Math.round(leg.length_m))
          }}<template v-if="leg.duration_s"> · {{ minutes(leg.duration_s) }}</template></span
        >
      </div>
      <small v-else>{{ message || '点高德规划，将两段路线的起终点坐标发给高德。' }}</small>
    </details>
  </div>
</template>
<style scoped>
.roadbook {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.meeting-map {
  flex: 1;
  min-height: 330px;
  position: relative;
  overflow: hidden;
}
.meeting-map :deep(.geo-canvas) {
  position: absolute;
  inset: 0;
}
.meeting-map :deep(.pin-face.focused) {
  transform: translateY(3px) scale(0.87);
}
.meeting-map :deep(.offline) {
  bottom: 5px;
  left: 6px;
  padding: 2px 6px;
}
.compact-name {
  display: flex;
  align-items: center;
  gap: 4px;
  position: absolute;
  left: 8px;
  top: 7px;
  max-width: min(70%, 260px);
  min-height: 32px;
  padding: 4px 9px;
  border-radius: 12px;
  background: var(--ink);
  box-shadow: 0 3px 12px #0e453528;
  color: white;
  font-size: 13px;
  font-weight: 600;
}
.compact-name span {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.routing {
  padding: 6px 12px;
  background: var(--surface);
}
summary,
.modes,
label,
.totals {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
}
summary {
  cursor: pointer;
  min-height: 38px;
  font-size: 14px;
  color: var(--brand);
  font-weight: 700;
}
.modes {
  flex-wrap: wrap;
  margin-bottom: 4px;
}
label b {
  font-weight: 800;
  color: var(--brand);
}
label + label b {
  color: #af345e;
}
select {
  width: auto;
  min-height: 38px;
  font-size: 13px;
  padding: 4px;
}
.totals {
  flex-wrap: wrap;
  font-size: 13px;
  font-weight: 650;
}
small {
  display: block;
  font-size: 12px;
  color: var(--muted);
  text-align: center;
}
@media (max-width: 1049px) {
  .meeting-map {
    min-height: clamp(198px, 28dvh, 296px);
  }
}
</style>
