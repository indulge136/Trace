<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { Minus, Plus, Maximize, MapPin } from 'lucide-vue-next'
import { useApp } from '@/store'
import type { DiscoveryPost, User } from '@/types'
import Avatar from './Avatar.vue'
import PostKind from './PostKind.vue'
export type Viewport = { center: [number, number]; zoom: number }
type Pin = {
  id: string
  name: string
  lat?: number | null
  lon?: number | null
  photo?: string
  placeId?: string
  kind?: DiscoveryPost['kind']
  author?: User
  body?: string
}
type Located = Pin & { lat: number; lon: number }
const props = defineProps<{
  points: Pin[]
  active?: string
  route?: boolean
  selectable?: boolean
  center?: [number, number]
  origin?: [number, number]
  moving?: boolean
  zoom?: number
  instantZoom?: boolean
  frame?: number
  segments?: string[][]
  tripPath?: [number, number][]
}>()
const emit = defineEmits<{
  select: [id: string]
  pick: [point: [number, number]]
  viewport: [value: Viewport]
}>()
const root = ref<HTMLElement>()
const app = useApp()
const controller = new AbortController()
const localMap = ref(false)
const mapReady = ref(false)
const grouped = ref<Located[]>([])
const cluster = ref<Located[]>([])
const bubble = ref<{ left: string; top: string; width: string }>()
const showPin = ref(true)
const selected = computed(() => located.value.find((p) => p.id === props.active && !!p.author))
const located = computed(() =>
  props.points.filter(
    (p): p is Located =>
      typeof p.lat === 'number' &&
      typeof p.lon === 'number' &&
      Number.isFinite(p.lat) &&
      Number.isFinite(p.lon),
  ),
)
const coords = (p: Located): L.LatLngTuple => [p.lat, p.lon]
let map: L.Map | undefined, pins: L.LayerGroup, observer: ResizeObserver | undefined
let picked: L.CircleMarker | undefined
let fitting = false
function positionBubble() {
  const pin = selected.value
  if (!map || !pin) {
    bubble.value = undefined
    return
  }
  const point = map.latLngToContainerPoint(coords(pin))
  const size = map.getSize()
  if (point.x < 0 || point.y < 0 || point.x > size.x || point.y > size.y) {
    bubble.value = undefined
    return
  }
  const width = Math.min(255, size.x - 124)
  const left = Math.max(62, Math.min(size.x - width - 62, point.x - width / 2))
  const minTop = props.moving ? 62 : 5
  const top = point.y >= minTop + 158 ? point.y - 158 : Math.min(point.y + 6, size.y - 117)
  bubble.value = { left: left + 'px', top: Math.max(minTop, top) + 'px', width: width + 'px' }
}
function viewChanged() {
  if (!map || fitting || props.frame == null) return
  showPin.value = false
  grouped.value = []
  const center = map.getCenter().wrap()
  emit('viewport', { center: [center.lat, center.lng], zoom: map.getZoom() })
}
function fit(allPins = false) {
  if (!map) return
  const all = [...located.value.map(coords), ...(props.tripPath ?? [])]
  fitting = true
  if (props.center && (!allPins || !all.length))
    map.setView(props.center, props.zoom ?? (props.selectable ? 16 : 14), { animate: false })
  else if (all.length)
    map.fitBounds(L.latLngBounds(all), {
      maxZoom: 15,
      paddingTopLeft: [56, 68],
      paddingBottomRight: [56, 29],
      animate: false,
    })
  else map.setView([30.581, 114.298], 12, { animate: false })
  fitting = false
  positionBubble()
  if (allPins) viewChanged()
}
function draw() {
  if (!map) return
  pins.clearLayers()
  grouped.value = []
  cluster.value = []
  positionBubble()
  const path = props.tripPath
  if (path && path.length > 1) {
    L.polyline(path, { color: '#fff', weight: 8, opacity: 0.9, interactive: false }).addTo(pins)
    L.polyline(path, {
      color: '#206bd2',
      weight: 4,
      opacity: 0.92,
      interactive: false,
      className: 'visit-path',
    }).addTo(pins)
    for (const [i, point] of [path[0], path[path.length - 1]].entries()) {
      const label = i ? '终' : '起'
      L.marker(point, {
        icon: L.divIcon({
          className: 'trip-end ' + (i ? 'finish' : 'start'),
          html: label,
          iconSize: [24, 24],
        }),
        title: label + '点',
        interactive: false,
        keyboard: false,
        zIndexOffset: -200,
      }).addTo(pins)
    }
  }
  if (props.origin) {
    L.circleMarker(props.origin, {
      color: '#fff',
      weight: 3,
      radius: 7,
      fillColor: '#2985e6',
      fillOpacity: 1,
      interactive: false,
    }).addTo(pins)
  }
  if (props.route) {
    for (const segment of props.segments || [located.value.map((p) => p.id)]) {
      const line = segment
        .map((id) => located.value.find((p) => p.id === id))
        .filter((p): p is Located => !!p)
      if (line.length > 1)
        L.polyline(line.map(coords), {
          color: '#087960',
          weight: 3,
          dashArray: '8 9',
          interactive: false,
        }).addTo(pins)
    }
  }
  const groups: Located[][] = []
  const clusterDistance = props.route ? 32 : map.getSize().x < 600 ? 46 : 60
  for (const item of located.value) {
    const pixel = map.latLngToLayerPoint(coords(item))
    const near = groups.find((g) => map!.latLngToLayerPoint(coords(g[0])).distanceTo(pixel) < clusterDistance)
    if (near) near.push(item)
    else groups.push([item])
  }
  for (const group of groups) {
    const active = group.find((p) => p.id === props.active)
    const first = active || group[0]
    const wrap = document.createElement('div')
    wrap.className = 'pin-face' + (active ? ' focused' : '')
    if (first.author && first.kind) wrap.classList.add(first.kind)
    if (active) cluster.value = group
    if (first.photo) {
      const img = new Image()
      img.alt = ''
      img.src = first.photo
      wrap.append(img)
    } else {
      wrap.textContent =
        first.kind === 'question'
          ? '?'
          : props.route
            ? String(located.value.indexOf(first) + 1)
            : first.name.slice(0, 1)
    }
    if (group.length > 1) {
      const badge = document.createElement('b')
      badge.textContent = String(group.length)
      wrap.append(badge)
    }
    const marker = L.marker(coords(first), {
      title: first.name,
      alt: first.name,
      keyboard: true,
      zIndexOffset: active ? 200 : 0,
      icon: L.divIcon({ className: 'trace-pin', html: wrap, iconSize: [50, 50], iconAnchor: [25, 54] }),
    }).addTo(pins)
    if (!first.author) {
      const popup = document.createElement('span')
      popup.textContent = first.name
      marker.bindTooltip(popup, {
        direction: 'top',
        offset: [0, -58],
        permanent: !!active,
        className: 'place-tag',
      })
    }
    marker.on('click', () => {
      if (group.length === 1 || first.author) {
        if (active && first.author && group.length > 1 && showPin.value) grouped.value = group
        else select(first.id)
      } else if (map && map.getZoom() < 17 && group.some((p) => p.lat !== first.lat || p.lon !== first.lon))
        map.fitBounds(L.latLngBounds(group.map(coords)), { maxZoom: 17, padding: [58, 58] })
      else grouped.value = group
    })
  }
}
function select(id: string) {
  grouped.value = []
  showPin.value = true
  emit('select', id)
}
function zoom(by: number) {
  if (map) map.setZoom(map.getZoom() + by)
}
onMounted(() => {
  map = L.map(root.value!, {
    zoomControl: false,
    zoomAnimation: !props.instantZoom,
    attributionControl: false,
    maxZoom: 19,
    minZoom: 2,
    zoomSnap: 0.25,
    scrollWheelZoom: !props.route && !props.selectable,
  })
  pins = L.layerGroup().addTo(map)
  fit()
  if (app.config.sample) {
    const layerMap = map
    import('./previewMap')
      .then(async ({ previewMap }) => {
        await previewMap(layerMap, controller.signal)
        if (!controller.signal.aborted) localMap.value = true
      })
      .catch(() => {
        localMap.value = false
      })
  }
  if (app.config.tile_url) {
    const tiles = L.tileLayer(app.config.tile_url, {
      maxZoom: 19,
      referrerPolicy: 'strict-origin-when-cross-origin',
    })
    tiles
      .on('tileload', () => {
        mapReady.value = true
      })
      .on('load', () => {
        mapReady.value = !!root.value?.querySelector('.leaflet-tile-loaded')
      })
      .addTo(map)
  }
  if (app.config.tile_url || app.config.sample) {
    L.control
      .attribution({ prefix: false, position: 'bottomright' })
      .addTo(map)
      .addAttribution(
        '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors',
      )
  }
  map.on('zoomend', draw)
  map.on('move zoom resize', positionBubble)
  map.on('moveend', viewChanged)
  map.on('click', ({ latlng }) => {
    showPin.value = !!grouped.value.length
    grouped.value = []
    if (!props.selectable || !map) return
    picked?.remove()
    picked = L.circleMarker(latlng, {
      color: '#fff',
      weight: 3,
      fillColor: '#087960',
      fillOpacity: 1,
      radius: 12,
    }).addTo(map)
    emit('pick', [latlng.lat, latlng.wrap().lng])
  })
  observer = new ResizeObserver(() => {
    fitting = true
    map?.invalidateSize({ pan: false })
    fitting = false
    positionBubble()
  })
  observer.observe(root.value!)
  draw()
})
watch(
  [() => props.points, () => props.frame, () => props.origin, () => props.tripPath],
  ([, frame], [, old]) => {
    if (frame == null || frame !== old) {
      showPin.value = !props.moving
      fit()
    }
    draw()
  },
)
watch(
  () => props.center,
  () => {
    if (props.frame == null) fit()
  },
)
watch(
  () => props.active,
  (id) => {
    if (!props.moving) showPin.value = true
    draw()
    const target = located.value.find((p) => p.id === id)
    if (target && map && props.frame == null) map.panInside(coords(target), { padding: [60, 100] })
  },
)
onBeforeUnmount(() => {
  controller.abort()
  observer?.disconnect()
  map?.remove()
  map = undefined
})
</script>
<template>
  <div class="geo-canvas">
    <div ref="root" class="map-body" :class="{ local: localMap }" aria-label="地点地图" />
    <div v-if="moving" class="aim" aria-hidden="true" />
    <div
      v-if="showPin && selected && selected.author && bubble && !grouped.length"
      :key="selected.id"
      class="pin-preview"
      :style="bubble"
    >
      <div class="pin-title">
        <PostKind :kind="selected.kind ?? 'note'" />
        <RouterLink :to="'/places/' + selected.placeId" :title="selected.name"
          ><b>{{ selected.name }}</b></RouterLink
        >
      </div>
      <RouterLink
        class="post-link"
        :to="(selected.kind === 'question' ? '/questions/' : '/records/') + selected.id"
      >
        <p>{{ selected.body || '查看照片' }}</p>
      </RouterLink>
      <RouterLink class="pin-author" :to="'/users/' + selected.author.id">
        <Avatar :user="selected.author" :size="18" /><span>{{ selected.author.display_name }}</span>
      </RouterLink>
      <button v-if="cluster.length > 1" class="cluster" type="button" @click="grouped = cluster">
        共 {{ cluster.length }} 条 ›
      </button>
    </div>
    <div class="geo-controls">
      <button type="button" title="适配全部地点" @click="fit(true)"><Maximize :size="17" /></button
      ><button type="button" title="放大" @click="zoom(1)"><Plus :size="19" /></button
      ><button type="button" title="缩小" @click="zoom(-1)"><Minus :size="19" /></button>
    </div>
    <span v-if="!mapReady" class="offline"
      ><MapPin :size="13" />{{ localMap ? '示意底图' : '点位示意' }}</span
    >
    <div v-if="grouped.length" class="group-list">
      <button v-for="p in grouped" :key="p.id" type="button" @click="select(p.id)">
        <span class="pin-title"
          ><PostKind v-if="p.author" :kind="p.kind ?? 'note'" /><b>{{ p.name }}</b></span
        >
        <span class="blurb" v-if="p.author">{{ p.author.display_name }} · {{ p.body || '照片' }}</span>
      </button>
    </div>
  </div>
</template>
<style scoped>
:deep(.trip-end) {
  display: grid;
  place-items: center;
  background: #1765c4;
  border: 2px solid white;
  color: white;
  font-size: 12px;
  font-weight: 700;
  border-radius: 50%;
  box-shadow: 0 2px 6px #12304944;
}
:deep(.trip-end.finish) {
  background: #b54b20;
}
.geo-canvas {
  isolation: isolate;
  position: relative;
  overflow: hidden;
  width: 100%;
  height: 100%;
  min-height: 0;
  background: #edf1e8;
}
.map-body {
  height: 100%;
  width: 100%;
  min-height: inherit;
  z-index: 0;
  background-color: #e5eee5;
  background-image:
    linear-gradient(#b4cbbb55 1px, transparent 1px), linear-gradient(90deg, #b4cbbb55 1px, transparent 1px),
    radial-gradient(circle at 28% 56%, #c5ddcf 0, transparent 41%),
    radial-gradient(circle at 80% 36%, #c1e5e7 0, transparent 50%);
  background-size:
    42px 42px,
    42px 42px,
    100% 100%,
    100% 100%;
}
:deep(.leaflet-control-attribution) {
  font-size: 11px;
  line-height: 1.5;
  background: #ffffffdc;
  padding-inline: 5px;
}
.map-body.local {
  background: #edf0ea;
}
:deep(.area-name) {
  color: #58736c;
  font-size: 15px;
  font-weight: 600;
  text-align: center;
  letter-spacing: 2px;
  text-shadow:
    0 0 3px white,
    1px 1px white,
    -1px -1px white;
}
.geo-controls,
.group-list,
.offline {
  display: flex;
  position: absolute;
  z-index: 1;
  overflow: hidden;
  background: #fffffff5;
  border-radius: 13px;
  box-shadow: 0 4px 16px #213c3420;
}
.geo-controls {
  bottom: 32px;
  right: 18px;
  flex-direction: column;
}
.geo-controls button {
  width: 40px;
  height: 40px;
  display: grid;
  place-items: center;
  color: var(--ink);
}
.geo-controls button:hover,
.group-list button:hover {
  background: var(--soft);
}
.geo-controls button + button {
  border-top: 1px solid var(--line);
}
.offline {
  left: 12px;
  bottom: 12px;
  font-size: 11px;
  align-items: center;
  gap: 3px;
  padding: 4px 9px;
  color: var(--muted);
  pointer-events: none;
}
.group-list {
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  flex-direction: column;
  max-height: 75%;
  overflow: auto;
  width: min(270px, 72%);
  max-width: calc(100% - 92px);
}
.group-list button {
  padding: 10px 14px;
  text-align: left;
  flex-shrink: 0;
}
:deep(.leaflet-tile-pane) {
  filter: saturate(0.72) brightness(1.02);
}
:deep(.leaflet-container) {
  font-family: inherit;
}
:deep(.pin-face) {
  width: 48px;
  height: 48px;
  display: grid;
  place-items: center;
  border-radius: 17px;
  background: var(--brand);
  color: white;
  font-weight: 700;
  font-size: 18px;
  position: relative;
  border: 3px solid white;
  box-shadow:
    0 4px 13px #0e443644,
    0 0 1px #164638;
  transition: transform 0.15s;
}
:deep(.pin-face img) {
  width: 100%;
  height: 100%;
  border-radius: 14px;
  object-fit: cover;
  overflow: hidden;
  min-height: 0;
}
:deep(.pin-face:after) {
  content: '';
  position: absolute;
  bottom: -9px;
  width: 0;
  height: 0;
  border: 7px solid transparent;
  border-top-color: #fff;
  border-bottom-width: 0;
}
:deep(.pin-face.review) {
  --pin: #d67c42;
}
:deep(.pin-face.note) {
  --pin: #0a967c;
}
:deep(.pin-face.question) {
  --pin: #816cc1;
}
:deep(.pin-face:is(.review, .note, .question)) {
  border-color: var(--pin);
  background: var(--pin);
}
:deep(.pin-face:is(.review, .note, .question):after) {
  border-top-color: var(--pin);
}
:deep(.pin-face.focused),
:deep(.pin-face:hover) {
  transform: translateY(-5px) scale(1.16);
  border-color: var(--pin, var(--brand));
  background: var(--pin, var(--brand));
  box-shadow:
    0 0 0 3px white,
    0 5px 18px #13372d4d;
}
:deep(.pin-face.focused:after),
:deep(.pin-face:hover:after) {
  border-top-color: var(--pin, var(--brand));
}
:deep(.pin-face b) {
  position: absolute;
  top: -8px;
  right: -8px;
  background: var(--pin, var(--brand));
  border: 2px solid white;
  border-radius: 20px;
  font-size: 12px;
  min-width: 23px;
  text-align: center;
  line-height: 19px;
}
:deep(.place-tag) {
  background: #113c33;
  color: white;
  font-size: 13px;
  line-height: 1.45;
  padding: 6px 11px;
  border: 0;
  border-radius: 9px;
  box-shadow: 0 3px 12px #0e453528;
  font-weight: 600;
}
:deep(.leaflet-tooltip-top:before) {
  border-top-color: #113c33;
}
.geo-controls {
  top: 16px;
  bottom: auto;
}
:deep(.place-tag) {
  width: max-content;
  max-width: min(216px, 46vw);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
@media (max-width: 899px) {
  :deep(.pin-face:not(.focused)) {
    transform: translateY(4px) scale(0.83);
  }
  :deep(.pin-face.focused) {
    transform: translateY(-2px) scale(1.04);
  }
  .geo-controls {
    right: 12px;
    top: 12px;
  }
  .geo-controls button {
    width: 36px;
    height: 35px;
  }
}
.pin-preview {
  position: absolute;
  z-index: 2;
  background: #fff;
  box-shadow:
    0 6px 22px #1838302b,
    0 1px 5px #13372920;
  border-radius: 15px;
  animation: appear 0.17s ease-out;
  display: grid;
  gap: 4px;
  padding: 9px 11px;
  grid-template-columns: minmax(0, 1fr);
}
.pin-title,
.pin-author {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}
.pin-title a,
.pin-author {
  position: relative;
  z-index: 1;
  width: fit-content;
  max-width: 100%;
  min-width: 0;
}
.pin-title a:hover,
.pin-author:hover {
  color: var(--brand);
}
.post-link:after {
  content: '';
  position: absolute;
  inset: 0;
}
.pin-preview .pin-title b {
  display: block;
}
.pin-title b,
.pin-preview p,
.pin-author span,
.blurb {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  line-height: 1.5;
}
.pin-title b {
  font-size: 14px;
}
.pin-preview p {
  font-size: 13px;
}
.pin-author,
.blurb {
  font-size: 12px;
  color: var(--muted);
}
.blurb {
  display: block;
  margin-top: 4px;
}
.group-list button + button {
  border-top: 1px solid var(--line);
}
.pin-preview:has(.cluster) .pin-author {
  padding-right: 62px;
}
.cluster {
  position: absolute;
  z-index: 2;
  bottom: 2px;
  right: 4px;
  color: var(--brand);
  font-size: 12px;
  padding: 5px 7px;
  font-weight: 600;
}
.aim {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  width: 19px;
  height: 19px;
  border-radius: 50%;
  background: #fff8;
  border: 2px solid #186c56;
  pointer-events: none;
  display: grid;
  place-items: center;
  box-shadow: 0 0 0 2px #fff;
}
.aim:before {
  content: '';
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #186c56;
}
@keyframes appear {
  from {
    opacity: 0.3;
    transform: translateY(4px) scale(0.98);
  }
}
</style>
