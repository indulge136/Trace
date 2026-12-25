<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { Minus, Plus, Maximize, MapPin } from 'lucide-vue-next'
import { useApp } from '@/store'
type Pin = {
  id: string
  name: string
  lat?: number | null
  lon?: number | null
  photo?: string
  kind?: string
  count?: number
}
type Located = Pin & { lat: number; lon: number }
const props = defineProps<{
  points: Pin[]
  active?: string
  route?: boolean
  selectable?: boolean
  center?: [number, number]
  segments?: string[][]
}>()
const emit = defineEmits<{
  select: [id: string]
  pick: [point: [number, number]]
  bounds: [bounds: { west: number; east: number; north: number; south: number }]
}>()
const root = ref<HTMLElement>()
const app = useApp()
const controller = new AbortController()
const localMap = ref(false)
const mapReady = ref(false)
const grouped = ref<Located[]>([])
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
function fit() {
  if (!map) return
  const all = located.value.map(coords)
  if (props.center) map.setView(props.center, props.selectable ? 16 : 14, { animate: false })
  else if (all.length)
    map.fitBounds(L.latLngBounds(all), {
      maxZoom: 15,
      paddingTopLeft: [58, 90],
      paddingBottomRight: [58, 36],
      animate: false,
    })
  else map.setView([30.581, 114.298], 12, { animate: false })
}
function draw() {
  if (!map) return
  pins.clearLayers()
  grouped.value = []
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
  for (const item of located.value) {
    const pixel = map.latLngToLayerPoint(coords(item))
    const near = groups.find(
      (g) => map!.latLngToLayerPoint(coords(g[0])).distanceTo(pixel) < (props.route ? 32 : 63),
    )
    if (near) near.push(item)
    else groups.push([item])
  }
  for (const group of groups) {
    const active = group.find((p) => p.id === props.active)
    const first = active || group[0]
    const wrap = document.createElement('div')
    wrap.className = 'pin-face' + (active ? ' focused' : '') + (first.kind === 'question' ? ' asking' : '')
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
    const popup = document.createElement('span')
    popup.textContent = first.name
    const marker = L.marker(coords(first), {
      title: first.name,
      alt: first.name,
      keyboard: true,
      zIndexOffset: active ? 200 : 0,
      icon: L.divIcon({ className: 'trace-pin', html: wrap, iconSize: [50, 50], iconAnchor: [25, 54] }),
    }).addTo(pins)
    marker.bindTooltip(popup, {
      direction: 'top',
      offset: [0, -58],
      permanent: !!active,
      className: 'place-tag',
    })
    marker.on('click', () => {
      if (group.length === 1) emit('select', first.id)
      else if (map && map.getZoom() < 17 && group.some((p) => p.lat !== first.lat || p.lon !== first.lon))
        map.fitBounds(L.latLngBounds(group.map(coords)), { maxZoom: 17, padding: [58, 58] })
      else grouped.value = group
    })
  }
}
function select(id: string) {
  grouped.value = []
  emit('select', id)
}
function zoom(by: number) {
  if (map) map.setZoom(map.getZoom() + by)
}
onMounted(() => {
  map = L.map(root.value!, {
    zoomControl: false,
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
  map.on('moveend', () => {
    if (!map) return
    const b = map.getBounds()
    if (b.getWest() >= -180 && b.getEast() <= 180)
      emit('bounds', { west: b.getWest(), east: b.getEast(), north: b.getNorth(), south: b.getSouth() })
  })
  map.on('click', ({ latlng }) => {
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
  observer = new ResizeObserver(() => map?.invalidateSize({ pan: false }))
  observer.observe(root.value!)
  draw()
})
watch(
  () => [props.center, props.points],
  () => {
    fit()
    draw()
  },
  { deep: true },
)
watch(
  () => props.active,
  (id) => {
    draw()
    const target = located.value.find((p) => p.id === id)
    if (target && map) map.panInside(coords(target), { padding: [60, 100] })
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
    <div class="geo-controls">
      <button type="button" title="适配全部地点" @click="fit"><Maximize :size="17" /></button
      ><button type="button" title="放大" @click="zoom(1)"><Plus :size="19" /></button
      ><button type="button" title="缩小" @click="zoom(-1)"><Minus :size="19" /></button>
    </div>
    <span v-if="!mapReady" class="offline"
      ><MapPin :size="13" />{{ localMap ? '示意底图' : '点位示意' }}</span
    >
    <div v-if="grouped.length" class="group-list">
      <button v-for="p in grouped" :key="p.id" type="button" @click="select(p.id)">{{ p.name }}</button>
    </div>
  </div>
</template>
<style scoped>
.geo-canvas {
  isolation: isolate;
  position: relative;
  overflow: hidden;
  width: 100%;
  height: 100%;
  min-height: 180px;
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
  min-width: 165px;
}
.group-list button {
  padding: 10px 14px;
  text-align: left;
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
:deep(.pin-face.asking) {
  background: var(--accent);
}
:deep(.pin-face.focused),
:deep(.pin-face:hover) {
  transform: translateY(-5px) scale(1.16);
  border-color: var(--brand);
  background: var(--brand);
}
:deep(.pin-face.focused:after),
:deep(.pin-face:hover:after) {
  border-top-color: var(--brand);
}
:deep(.pin-face b) {
  position: absolute;
  top: -8px;
  right: -8px;
  background: var(--brand);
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
  max-width: 216px;
  white-space: normal;
  overflow-wrap: anywhere;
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
  .geo-controls {
    right: 12px;
    top: 12px;
  }
  .geo-controls button {
    width: 36px;
    height: 35px;
  }
}
</style>
