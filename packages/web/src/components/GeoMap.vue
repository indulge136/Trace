<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as L from 'leaflet'
import { amapCRS, mountAMap } from './amap'
import 'leaflet/dist/leaflet.css'
import { Minus, Plus, Maximize, MapPin, Scan, Focus } from 'lucide-vue-next'
import { useApp } from '@/store'
import type { DiscoveryPost, User } from '@/types'
import Avatar from './Avatar.vue'
import PostKind from './PostKind.vue'
import type { Leg, RouteStop, Trail } from './footprints'
import { drawRoutes, stopIcon } from './routeLayer'
import { pinMotion } from './pinMotion'
import { nearbyPins } from './nearbyPins'
import { Density, type WeightedPoint } from './density'
export type Viewport = {
  center: [number, number]
  zoom: number
  bounds?: { south: number; north: number; west: number; east: number }
  zoomChanged?: boolean
  reset?: boolean
}
type Pin = {
  id: string
  name: string
  lat?: number | null
  lon?: number | null
  photo?: string
  symbol?: string
  caution?: boolean
  placeId?: string
  city?: string | null
  kind?: DiscoveryPost['kind']
  author?: User
  body?: string
  read?: boolean
  fresh?: boolean
  remaining?: string
  stop?: RouteStop
}
type Located = Pin & { lat: number; lon: number }
const props = defineProps<{
  points?: Pin[]
  active?: string
  followActive?: boolean
  entrance?: number | string
  trail?: Trail
  playback?: { leg?: Leg; progress: number; running: boolean; reduced: boolean; overview: boolean }
  cityTrail?: Trail
  selectable?: boolean
  center?: [number, number]
  origin?: [number, number]
  radiusMeters?: number
  limitPins?: boolean
  heat?: WeightedPoint[]
  circle?: { center: [number, number]; radius: number }
  moving?: boolean
  zoom?: number
  instantZoom?: boolean
  frame?: number
  tripPath?: [number, number][]
  albumLines?: { points: [number, number][]; planned: boolean; from?: 'A' | 'B' }[]
}>()
const emit = defineEmits<{
  select: [id: string]
  posts: [ids: string[]]
  pick: [point: [number, number]]
  viewport: [value: Viewport]
}>()
const root = ref<HTMLElement>()
const base = ref<HTMLElement>()
const amap = ref(false)
const fallingBack = ref(false)
let stopMap: (() => void) | undefined
const app = useApp()
const controller = new AbortController()
const motion = pinMotion(controller.signal)
const localMap = ref(false)
const mapReady = ref(false)
const grouped = ref<Located[]>([])
const cluster = ref<Located[]>([])
const bubble = ref<{ compact: boolean; style: { left: string; top: string; width: string } }>()
const showPin = ref(true)
const focusedArea = ref(false)
const meeting = computed(() => props.albumLines?.some((line) => line.from))
const frequentStops = computed(() =>
  props.trail?.mode === 'all' ? props.trail.stops.filter((stop) => stop.visitDays >= 2) : [],
)
const selected = computed(() => located.value.find((p) => p.id === props.active && !!p.author))
const located = computed<Located[]>(() => {
  if (props.trail)
    return props.trail.stops.map((stop) => ({
      id: stop.id,
      name: stop.name,
      lat: stop.lat,
      lon: stop.lon,
      stop,
    }))
  return (props.points ?? []).filter(
    (p): p is Located =>
      typeof p.lat === 'number' &&
      typeof p.lon === 'number' &&
      Number.isFinite(p.lat) &&
      Number.isFinite(p.lon),
  )
})
const coords = (p: Located): L.LatLngTuple => [p.lat, p.lon]
let map: L.Map | undefined, pins: L.LayerGroup, observer: ResizeObserver | undefined
let picked: L.CircleMarker | undefined
let fitting = false
let fittedRadius = false
let faceOffset: L.Point | undefined
let pressedBadge: Element | null = null
let lastZoom = 0
let following = false

// During playback update only the moving path and traveler between stops.
let advance: ((progress: number) => L.LatLng) | undefined
let head: L.LatLng | undefined
const travelerPosition = ref('')
function positionTraveler() {
  if (!head || !map) {
    travelerPosition.value = ''
    return
  }
  const point = map.latLngToContainerPoint(head)
  if (!props.playback?.leg) {
    // Leave the photo, the reaction and the time on the active pin tappable.
    point.x += point.x + 107 < map.getSize().x ? 40 : -40
    point.y += 13
  }
  travelerPosition.value = `translate3d(${point.x}px, ${point.y}px, 0)`
}
function advanceTraveler() {
  if (!props.playback) return
  if (advance) head = advance(props.playback.progress)
  else {
    const stop = located.value.find((p) => p.id === props.active)
    head = stop ? L.latLng(coords(stop)) : undefined
  }
  positionTraveler()
}
function followTraveler(animate: boolean) {
  const playback = props.playback
  if (!map || !playback) return
  if (playback.overview && located.value.length > 1) {
    map.flyToBounds(L.latLngBounds(located.value.map(coords)), {
      paddingTopLeft: [36, 46],
      paddingBottomRight: [70, 48],
      maxZoom: 15.5,
      animate: animate && !playback.reduced,
      duration: 0.55,
    })
    return
  }
  const leg = playback.leg
  const stop = leg?.from ?? located.value.find((p) => p.id === props.active)
  if (!stop) return
  const size = map.getSize()
  const padding = L.point(Math.min(160, size.x * 0.48), Math.min(126, size.y * 0.72))
  let center = L.latLng(coords(stop))
  let zoom = size.y < 250 ? 14.5 : 15
  if (leg) {
    const bounds = L.latLngBounds(coords(leg.from), coords(leg.to))
    center = bounds.getCenter()
    zoom = Math.min(15, map.getBoundsZoom(bounds, false, padding))
  } else {
    // Keep the last short hop in view, with more room around the new stop.
    const previous = props.trail?.legs.find((segment) => segment.to.id === stop.id)?.from
    if (previous) {
      const extended = L.latLng(
        stop.lat + (stop.lat - previous.lat) * 0.35,
        stop.lon + (stop.lon - previous.lon) * 0.35,
      )
      const bounds = L.latLngBounds(coords(previous), extended)
      const contextZoom = map.getBoundsZoom(bounds, false, padding)
      if (contextZoom >= 12.75) {
        center = bounds.getCenter()
        zoom = Math.min(15.5, contextZoom)
      }
    }
  }
  if (animate && !playback.reduced) map.flyTo(center, zoom, { duration: 0.34 })
  else map.setView(center, zoom, { animate: false })
}

// Leaflet keeps the longitude of the current world copy when crossing 180°.
function onScreen(point: L.LatLngTuple): L.LatLngTuple {
  if (!props.limitPins || !map) return point
  const copies = Math.round((map.getCenter().lng - point[1]) / 360)
  return [point[0], point[1] + 360 * copies]
}

function positionBubble() {
  const pin = selected.value
  if (!map || !pin) {
    bubble.value = undefined
    return
  }
  const point = map.latLngToContainerPoint(onScreen(coords(pin)))
  const size = map.getSize()
  if (point.x < 0 || point.y < 0 || point.x > size.x || point.y > size.y) {
    bubble.value = undefined
    return
  }
  const face = faceOffset ? point.add(faceOffset) : point
  const gutter = Math.min(62, Math.max(8, (size.x - 182) / 2))
  const width = Math.min(264, size.x - 2 * gutter)
  const left = Math.max(gutter, Math.min(size.x - width - gutter, face.x - width / 2))
  const minTop = props.moving ? 62 : 5
  // Reserve the pin above its anchor and leave space for the map credits below.
  const compact = size.y < 350
  const bubbleHeight = compact ? 65 : 90
  const topEdge = face.y - (faceOffset ? 42 : 76)
  const bottomEdge = face.y + (faceOffset ? 40 : 6)
  const above = topEdge - minTop
  const below = size.y - 33 - bottomEdge
  const top =
    above >= bubbleHeight || above > below
      ? topEdge - bubbleHeight
      : Math.min(bottomEdge, size.y - 33 - bubbleHeight)
  bubble.value = {
    compact,
    style: { left: left + 'px', top: Math.max(minTop, top) + 'px', width: width + 'px' },
  }
}
function viewChanged(reset = false) {
  if (!map || fitting) return
  if (props.limitPins) draw()
  if (props.frame == null) return
  showPin.value = false
  grouped.value = []
  const center = map.getCenter().wrap()
  const view: Viewport = { center: [center.lat, center.lng], zoom: map.getZoom() }
  if (props.limitPins) {
    if (!reset) fittedRadius = false
    const bounds = map.getBounds()
    const wholeWorld = bounds.getEast() - bounds.getWest() >= 360
    view.bounds = {
      south: bounds.getSouth(),
      north: bounds.getNorth(),
      west: wholeWorld ? -180 : bounds.getSouthWest().wrap().lng,
      east: wholeWorld ? 180 : bounds.getNorthEast().wrap().lng,
    }
    view.zoomChanged = view.zoom !== lastZoom
    view.reset = reset
    lastZoom = view.zoom
  }
  emit('viewport', view)
}
function stopFollow() {
  if (!map || !following) return
  const before = fitting
  fitting = true
  map.stop()
  following = false
  fitting = before
}

function followPin(target: Located) {
  if (!map) return
  stopFollow()
  const position = onScreen(coords(target))
  const pixel = map.latLngToContainerPoint(position)
  const size = map.getSize()
  const glide = !!target.author && !motion.reduced.matches
  const x = glide ? Math.min(124, size.x * 0.25) : Math.min(72, size.x / 3)
  const top = glide ? Math.min(124, Math.max(70, size.y * 0.33)) : Math.min(70, size.y / 2)
  const bottom = glide ? Math.min(92, size.y * 0.25) : 28
  const shift = L.point(
    pixel.x - Math.max(x, Math.min(pixel.x, size.x - x)),
    pixel.y - Math.max(top, Math.min(pixel.y, size.y - bottom)),
  ).round()
  if (!shift.x && !shift.y) return
  // Short pans keep the selected item in the safe area. Jump for a distant
  // result instead of flying through several cities while the list scrolls.
  const distance = shift.distanceTo([0, 0])
  if (glide && distance > 4 && distance < Math.min(360, size.x, size.y)) {
    following = true
    map.panBy(shift, { animate: true, duration: 0.23, easeLinearity: 0.35 })
    return
  }
  fitting = true
  try {
    map.panBy(shift, { animate: false })
  } finally {
    fitting = false
  }
}

function fit(allPins = false) {
  if (!map) return
  stopFollow()
  focusedArea.value = false
  const all = [
    ...located.value.map(coords),
    ...(props.tripPath ?? []),
    ...(props.albumLines?.flatMap((line) => line.points) ?? []),
  ]
  const multiDay = props.trail && props.trail.mode !== 'today'
  fitting = true
  fittedRadius = false
  if (props.circle && !allPins && props.circle.radius > 0) {
    map.fitBounds(L.latLng(props.circle.center).toBounds(props.circle.radius * 2), {
      maxZoom: 17,
      padding: [38, 38],
      animate: false,
    })
  } else if (props.origin && props.radiusMeters && (allPins || !props.center || props.zoom == null)) {
    const origin = L.latLng(props.origin)
    const size = map.getSize()
    const padding = L.point(Math.min(100, size.x / 4), Math.min(80, size.y / 8))
    const zoom = map.getBoundsZoom(origin.toBounds(2 * props.radiusMeters), false, padding)
    map.setView(origin, zoom, { animate: false })
    fittedRadius = true
  } else if (props.center && (!allPins || !all.length))
    map.setView(props.center, props.zoom ?? (props.selectable ? 16 : 14), { animate: false })
  else if (all.length)
    map.fitBounds(L.latLngBounds(all), {
      maxZoom: props.trail || meeting.value ? 17 : 15,
      paddingTopLeft: meeting.value ? [86, 72] : multiDay ? [23, 38] : props.trail ? [32, 55] : [56, 68],
      paddingBottomRight: meeting.value ? [82, 58] : multiDay ? [62, 45] : props.trail ? [74, 73] : [56, 29],
      animate: false,
    })
  else map.setView([30.581, 114.298], 12, { animate: false })
  fitting = false
  positionBubble()
  if (allPins) viewChanged(true)
  else lastZoom = map.getZoom()
}
function zoomToFrequent() {
  if (focusedArea.value) return fit(true)
  if (!map || !frequentStops.value.length) return
  focusedArea.value = true
  map.fitBounds(L.latLngBounds(frequentStops.value.map(coords)), {
    maxZoom: 17,
    paddingTopLeft: [23, 58],
    paddingBottomRight: [62, 40],
  })
}

// Keep the active card first, then use feed order within each visibility band.
function visiblePins(pixels: Map<string, L.Point>, size: L.Point) {
  const visible: Located[] = []
  const edges: Located[] = []
  for (const item of located.value) {
    const { x, y } = pixels.get(item.id)!
    if (x < 0 || y < 0 || x > size.x || y > size.y) continue
    if (item.id === props.active) visible.unshift(item)
    else if (y < 54 || x < 25 || x > size.x - 25) edges.push(item)
    else visible.push(item)
  }
  return visible.concat(edges)
}

function draw() {
  if (!map) return
  pins.clearLayers()
  grouped.value = []
  cluster.value = []
  const path = props.tripPath
  if (props.heat) new Density(props.heat).addTo(pins)
  if (props.circle) {
    L.circle(props.circle.center, {
      radius: props.circle.radius,
      weight: 2,
      color: '#18784d',
      fillOpacity: 0.12,
      interactive: false,
      dashArray: '5 5',
    }).addTo(pins)
  }
  for (const { points, planned, from } of props.albumLines ?? []) {
    const approach = from === 'A' ? '#147844' : '#bb3e67'
    if (from && points.length) {
      // Point the labels away from the meeting pin, including when the two
      // departures are close enough to share a screen pixel.
      const origin = map.latLngToContainerPoint(points[0])
      const end = map.latLngToContainerPoint(points[points.length - 1])
      const left = Math.abs(origin.x - end.x) < 6 ? from === 'A' : origin.x < end.x
      const above = origin.y < end.y - 32
      L.circleMarker(points[0], {
        radius: 5,
        weight: 2,
        color: 'white',
        fillColor: approach,
        fillOpacity: 1,
        interactive: false,
      }).addTo(pins)
      L.marker(points[0], {
        keyboard: false,
        interactive: false,
        zIndexOffset: 450,
        icon: L.divIcon({
          className: 'meet-origin from-' + from,
          html: from,
          iconSize: [26, 26],
          iconAnchor: [left ? 28 : -2, above ? 28 : -2],
        }),
      }).addTo(pins)
    }
    if (points.length < 2) continue
    L.polyline(points, { color: '#fff', weight: 7, interactive: false }).addTo(pins)
    L.polyline(points, {
      color: from ? approach : planned ? '#bf652d' : '#158346',
      className: from ? 'meet-path' : planned ? 'atlas-planned' : 'atlas-actual',
      dashArray: planned ? '7 7' : undefined,
      weight: 4,
      interactive: false,
    }).addTo(pins)
  }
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
  let originDot: L.CircleMarker | undefined
  if (props.origin) {
    const origin = onScreen(props.origin)
    if (props.radiusMeters) {
      // A nearby photo can sit directly on top of the user's location.
      if (!map.getPane('location')) {
        const pane = map.createPane('location')
        pane.style.zIndex = '610'
        pane.style.pointerEvents = 'none'
      }
      L.circle(origin, {
        className: 'nearby-radius',
        radius: props.radiusMeters,
        color: '#188547',
        opacity: 0.8,
        weight: 2,
        fillColor: '#33aa5d',
        fillOpacity: 0.1,
        interactive: false,
      }).addTo(pins)
    }
    originDot = L.circleMarker(origin, {
      pane: props.radiusMeters ? 'location' : 'overlayPane',
      className: props.radiusMeters ? 'nearby-origin' : '',
      color: '#fff',
      weight: 3,
      radius: props.radiusMeters ? 8 : 7,
      fillColor: '#2985e6',
      fillOpacity: 1,
      interactive: false,
    }).addTo(pins)
  }
  if (props.trail) advance = drawRoutes(map, pins, props.trail, props.playback?.leg)
  if (props.playback) advanceTraveler()
  if (props.cityTrail && map.getZoom() < 10) drawRoutes(map, pins, props.cityTrail)
  const routeSpacing = { today: 40, frequent: 25, all: 10 }
  const size = map.getSize()
  const clusterDistance = props.trail
    ? routeSpacing[props.trail.mode]
    : props.heat
      ? 22
      : size.x < 600
        ? 46
        : 60
  const pixels = new Map(located.value.map((p) => [p.id, map!.latLngToContainerPoint(onScreen(coords(p)))]))
  const limit = props.limitPins ? Math.min(24, Math.max(6, Math.floor((size.x * size.y) / 10500))) : Infinity
  const candidates = props.limitPins ? visiblePins(pixels, size) : located.value
  const layout =
    props.limitPins && props.radiusMeters && props.origin
      ? nearbyPins(
          candidates,
          pixels,
          size,
          map.latLngToContainerPoint(onScreen(props.origin)),
          props.active,
          limit,
        )
      : undefined
  const groups: Located[][] = layout?.groups ?? []
  if (!layout) {
    for (const item of candidates) {
      const pixel = pixels.get(item.id)!
      const near = groups.find((g) => pixels.get(g[0].id)!.distanceTo(pixel) < clusterDistance)
      if (near) near.push(item)
      else if (groups.length < limit) groups.push([item])
    }
  }
  faceOffset = props.active ? layout?.placements.get(props.active)?.offset : undefined
  positionBubble()
  if (props.entrance != null) {
    const center = props.origin ? map.latLngToContainerPoint(onScreen(props.origin)) : size.divideBy(2)
    const visible = groups.map((group) => {
      const first = group.find((p) => p.id === props.active) || group[0]
      return {
        id: first.id,
        position: pixels.get(first.id)!,
        fresh: group.some((p) => p.fresh && !p.read),
      }
    })
    motion.layout(props.entrance, visible, props.active, center, [root.value, base.value], !!props.trail)
    if (props.radiusMeters) motion.locate(originDot?.getElement())
  }
  for (const group of groups) {
    const active = group.find((p) => p.id === props.active)
    const first = active || group[0]
    if (props.heat) {
      const dot = L.circleMarker(coords(first), {
        className: 'heat-stop',
        radius: active ? 9 : 5,
        stroke: true,
        color: '#fff',
        weight: 2,
        fillColor: '#173923',
        fillOpacity: 0.95,
        bubblingMouseEvents: false,
      }).addTo(pins)
      const text = document.createElement('span')
      text.textContent = first.name
      const cityLabel = !active && first.city && map.getZoom() < 10
      if (cityLabel) text.textContent = first.city!
      dot.bindTooltip(text, {
        permanent: !!active || !!cityLabel,
        direction: 'top',
        className: 'place-tag',
        offset: [0, -10],
      })
      dot.on('click', () => {
        if (group.length === 1) select(first.id)
        else if (map && map.getZoom() < 17 && group.some((p) => p.lat !== first.lat || p.lon !== first.lon))
          map.fitBounds(L.latLngBounds(group.map(coords)), { maxZoom: 17, padding: [58, 58] })
        else grouped.value = group
      })
      continue
    }
    if (props.trail && first.stop) {
      const stop = first.stop
      const showTime = props.trail.mode === 'today' && groups.length <= 6
      const pixel = pixels.get(first.id)!
      const belowOccupied =
        showTime &&
        groups.some(([point]) => {
          const gap = pixels.get(point.id)!.subtract(pixel)
          return gap.y > 0 && gap.y < 85 && Math.abs(gap.x) < 45
        })
      const icon = stopIcon(
        stop,
        props.trail.mode,
        !!active,
        group.length,
        showTime ? (belowOccupied ? 'above' : 'below') : undefined,
      )
      const marker = L.marker(coords(first), {
        title: first.name,
        icon,
        keyboard: true,
        zIndexOffset: active ? 400 : 0,
      }).addTo(pins)
      if (props.entrance != null) motion.decorate(marker.getElement()?.querySelector('.stop-face'), first.id)
      marker
        .getElement()
        ?.setAttribute(
          'aria-label',
          first.name +
            ' · ' +
            (props.trail.mode === 'today' ? stop.occurred_at.slice(11, 16) : stop.visitDays + ' 天'),
        )
      marker.on('click', () => {
        if (group.length === 1) select(first.id)
        else if (map && map.getZoom() < 18 && group.some((p) => p.lat !== first.lat || p.lon !== first.lon)) {
          map.fitBounds(L.latLngBounds(group.map(coords)), { maxZoom: 18, padding: [68, 70] })
        } else grouped.value = group
      })
      continue
    }
    const wrap = document.createElement('div')
    wrap.className = 'pin-face' + (active ? ' focused' : '')
    const placement = layout?.placements.get(first.id)
    if (placement) {
      wrap.classList.add('oriented')
      wrap.classList.toggle('small', !!layout?.compact)
      wrap.style.setProperty('--bearing', placement.bearing + 'deg')
    }
    if (first.caution) wrap.classList.add('caution')
    if (first.author && first.kind) wrap.classList.add(first.kind)
    if (first.author) {
      const fresh = group.some((item) => item.fresh && !item.read)
      const read = group.every((item) => item.read)
      wrap.classList.toggle('already-read', read)
      if (fresh) {
        const dot = document.createElement('span')
        dot.className = 'unread-dot'
        wrap.append(dot)
      }
    }
    if (props.entrance != null) motion.decorate(wrap, first.id)
    if (active) cluster.value = group
    const fallback =
      first.symbol ??
      (first.kind === 'question'
        ? '?'
        : Array.from(first.name)
            .slice(0, first.author ? 2 : 1)
            .join(''))
    if (first.photo) {
      const img = new Image()
      img.alt = ''
      img.onerror = () => img.replaceWith(fallback)
      img.src = first.photo
      wrap.append(img)
    } else {
      wrap.append(fallback)
    }
    if (group.length > 1) {
      const badge = document.createElement('b')
      badge.textContent = String(group.length)
      wrap.append(badge)
    }
    const marker = L.marker(onScreen(coords(first)), {
      title: first.name,
      alt: first.name + (first.read ? ' · 已看' : first.fresh ? ' · 新发布' : ''),
      keyboard: true,
      autoPanOnFocus: !props.limitPins,
      zIndexOffset: active ? 200 : 0,
      icon: L.divIcon({
        className: 'trace-pin',
        html: wrap,
        iconSize: [50, 50],
        iconAnchor: placement ? L.point(24, 24).subtract(placement.offset) : [25, 54],
      }),
    }).addTo(pins)
    if (first.author) {
      const count = group.length > 1 ? ' · 共 ' + group.length + ' 条' : ''
      marker.getElement()?.setAttribute('aria-label', first.name + ' · ' + first.author.display_name + count)
    }
    if (!first.author && !meeting.value) {
      const popup = document.createElement('span')
      const cityLabel = !active && first.city && map.getZoom() < 10
      const pixel = pixels.get(first.id)!
      const nearBottom = cityLabel && size.y - pixel.y < 75
      popup.textContent = cityLabel ? first.city! : first.name
      marker.bindTooltip(popup, {
        direction: nearBottom ? 'auto' : cityLabel ? 'bottom' : 'top',
        offset: nearBottom ? [pixel.x < size.x / 2 ? 21 : -21, -28] : cityLabel ? [0, 3] : [0, -58],
        permanent: !!active || !!cityLabel,
        className: 'place-tag',
      })
    }
    marker.on('click', ({ originalEvent }) => {
      if (group.length === 1 || first.author) {
        const hitCount =
          pressedBadge === wrap ||
          (originalEvent.target instanceof HTMLElement && originalEvent.target.tagName === 'B')
        pressedBadge = null
        if (first.author && group.length > 1 && (hitCount || (active && showPin.value))) openGroup(group)
        else select(first.id)
      } else if (map && map.getZoom() < 17 && group.some((p) => p.lat !== first.lat || p.lon !== first.lon))
        map.fitBounds(L.latLngBounds(group.map(coords)), { maxZoom: 17, padding: [58, 58] })
      else grouped.value = group
    })
  }
}
function openGroup(group: Located[]) {
  if (!props.limitPins) {
    grouped.value = group
    return
  }
  showPin.value = true
  emit(
    'posts',
    group.map((post) => post.id),
  )
}
function select(id: string) {
  grouped.value = []
  showPin.value = true
  emit('select', id)
}
function zoom(by: number) {
  stopFollow()
  if (map) map.setZoom(map.getZoom() + by)
}
onMounted(() => {
  map = L.map(root.value!, {
    zoomControl: false,
    crs: app.config.amap_key ? amapCRS : L.CRS.EPSG3857,
    zoomAnimation: !props.instantZoom && !app.config.amap_key && !motion.reduced.matches,
    trackResize: !props.limitPins,
    attributionControl: false,
    maxZoom: 19,
    // Keep pinch gestures within the zoom range supported by the basemap.
    bounceAtZoomLimits: !app.config.amap_key,
    minZoom: app.config.amap_key ? 3 : 2,
    zoomSnap: 0.25,
    scrollWheelZoom: !props.trail && !props.selectable,
  })
  pins = L.layerGroup().addTo(map)
  showPin.value = !props.radiusMeters && !props.moving
  fit()
  if (props.playback) {
    followTraveler(false)
    map.on('move zoom resize', positionTraveler)
  }
  function localLayers(map: L.Map) {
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
  }
  if (app.config.amap_key && base.value) {
    stopMap = mountAMap(
      base.value,
      map,
      app.config.amap_key,
      () => {
        amap.value = mapReady.value = true
      },
      () => {
        if (!map) return
        fallingBack.value = true
        const center = map.getCenter()
        map.options.crs = L.CRS.EPSG3857
        fitting = true
        map.setView(center, map.getZoom(), { reset: true } as L.ZoomPanOptions)
        fitting = false
        localLayers(map)
        draw()
        app.toast('高德地图未加载，已切换备用底图')
      },
    )
  } else localLayers(map)
  if (!props.limitPins) map.on('zoomend', draw)
  map.on('move zoom resize', positionBubble)
  map.on('moveend', () => {
    if (following) {
      following = false
      if (!fitting) draw()
      return
    }
    viewChanged()
  })
  function interrupt(event: Event) {
    // Settling a growing pin can put its photo under the pointer between down
    // and up. Keep the press on the count badge tied to that same marker.
    const target = event.target
    pressedBadge =
      event.type === 'pointerdown' && target instanceof HTMLElement && target.tagName === 'B'
        ? target.closest('.pin-face')
        : null
    stopFollow()
    motion.settle()
  }
  for (const event of ['pointerdown', 'wheel', 'keydown']) {
    root.value!.addEventListener(event, interrupt, {
      capture: true,
      passive: true,
      signal: controller.signal,
    })
  }
  motion.reduced.addEventListener('change', stopFollow, { signal: controller.signal })
  map.on('click', ({ latlng }) => {
    showPin.value = !!grouped.value.length
    grouped.value = []
    if (!props.selectable || !map) return
    picked?.remove()
    picked = L.circleMarker(latlng, {
      color: '#fff',
      weight: 3,
      fillColor: '#158346',
      fillOpacity: 1,
      radius: 12,
    }).addTo(map)
    emit('pick', [latlng.lat, latlng.wrap().lng])
  })
  observer = new ResizeObserver(() => {
    if (!map) return
    const prevSize = map.getSize()
    fitting = true
    map.invalidateSize({ pan: !!props.trail || props.limitPins })
    fitting = false
    if (!prevSize.equals(map.getSize())) {
      if (props.playback) followTraveler(false)
      else if (props.trail || props.albumLines || fittedRadius) fit()
      if (props.limitPins) draw()
    }
    positionBubble()
  })
  observer.observe(root.value!)
  draw()
})
watch(
  [
    located,
    () => props.frame,
    () => props.radiusMeters,
    () => props.origin,
    () => props.tripPath,
    () => props.albumLines,
    () => props.heat,
    () => props.circle,
    () => props.playback?.leg,
    () => props.entrance,
  ],
  ([, frame, radius, origin], [, oldFrame, oldRadius, oldOrigin]) => {
    const recentered = radius && (origin?.[0] !== oldOrigin?.[0] || origin?.[1] !== oldOrigin?.[1])
    if (frame == null || frame !== oldFrame || radius !== oldRadius || recentered) {
      // Keep a manually zoomed viewport clear until the user selects or scrolls to a post.
      showPin.value = !radius && !props.moving && !(props.limitPins && props.zoom != null)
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
  [() => props.active, () => props.frame, () => props.radiusMeters],
  ([id, frame, radius], [oldId, oldFrame, oldRadius]) => {
    if (props.playback) return
    // The first result of a viewport refresh must not pull the camera off the user's center.
    if (id === oldId || (props.limitPins && (frame !== oldFrame || radius !== oldRadius))) return
    if (!props.moving || props.followActive) showPin.value = true
    const target = located.value.find((p) => p.id === id)
    if (!target || !map) return draw()
    if (frame == null) {
      map.panInside(coords(target), {
        paddingTopLeft: [42, 50],
        paddingBottomRight: [72, 68],
        animate: motion.reduced.matches ? false : undefined,
      })
    } else if (props.followActive && !props.moving) {
      followPin(target)
    }
    draw()
  },
)
watch(() => props.playback?.progress, advanceTraveler)
watch(
  [
    () => props.playback?.leg,
    () => props.active,
    () => props.playback?.running,
    () => props.playback?.overview,
  ],
  ([leg, id, running, overview], [previousLeg, previousId, wasRunning, wasOverview]) => {
    if (!props.playback || !map) return
    if (id !== previousId && leg === previousLeg) draw()
    if (leg !== previousLeg || id !== previousId || overview !== wasOverview)
      followTraveler(!!running || !!wasRunning)
    else if (running && leg) followTraveler(true)
    else if (!running && wasRunning) map.stop()
  },
)
onBeforeUnmount(() => {
  stopFollow()
  controller.abort()
  observer?.disconnect()
  stopMap?.()
  map?.remove()
  map = undefined
})
</script>
<template>
  <div class="geo-canvas" :class="{ routes: !!trail, local: localMap, amap }">
    <div v-if="app.config.amap_key" class="amap-base" ref="base" />
    <div ref="root" class="map-body" :aria-label="trail ? '足迹路线图' : '地点地图'" />
    <div v-if="travelerPosition" class="traveler" :style="{ transform: travelerPosition }">
      <slot name="traveler" />
    </div>
    <div v-if="moving" class="aim" aria-hidden="true" />
    <div
      v-if="showPin && selected && selected.author && bubble && !grouped.length"
      :key="selected.id + ':' + (entrance ?? '')"
      class="pin-preview"
      :class="{ compact: bubble.compact }"
      :style="bubble.style"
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
        <p>
          <strong v-if="selected.remaining" class="remaining">{{ selected.remaining }} · </strong
          >{{ selected.body || '查看照片' }}
        </p>
      </RouterLink>
      <RouterLink class="pin-author" :to="'/users/' + selected.author.id">
        <Avatar :user="selected.author" :size="18" /><span>{{ selected.author.display_name }}</span>
      </RouterLink>
      <button
        v-if="cluster.length > 1"
        class="cluster"
        type="button"
        aria-haspopup="dialog"
        @click="openGroup(cluster)"
      >
        共 {{ cluster.length }} 条 ›
      </button>
    </div>
    <button
      v-if="frequentStops.length > 1 && frequentStops.length < located.length"
      class="focus-area"
      type="button"
      @click="zoomToFrequent"
    >
      <Focus :size="15" />{{ focusedArea ? '查看全图' : '聚焦常去地' }}
    </button>
    <div class="geo-controls">
      <button type="button" title="适配全部地点" @click="fit(true)">
        <Scan v-if="trail" :size="18" /><Maximize v-else :size="17" /></button
      ><button type="button" title="放大" @click="zoom(1)"><Plus :size="19" /></button
      ><button type="button" title="缩小" @click="zoom(-1)"><Minus :size="19" /></button>
    </div>
    <span v-if="!mapReady" class="offline"
      ><MapPin :size="13" />{{
        localMap ? '示意底图' : app.config.amap_key && !fallingBack ? '地图加载中' : '点位示意'
      }}</span
    >
    <div v-if="grouped.length" class="group-list">
      <button v-for="p in grouped" :key="p.id" type="button" @click="select(p.id)">
        <span class="pin-title"
          ><PostKind v-if="p.author" :kind="p.kind ?? 'note'" /><b>{{ p.name }}</b></span
        >
        <span class="blurb" v-if="p.stop"
          >{{ p.stop.occurred_at.slice(5, 16).replace('T', ' ') }} · {{ p.stop.body || '查看照片' }}</span
        >
        <span class="blurb" v-if="p.author">{{ p.author.display_name }} · {{ p.body || '照片' }}</span>
      </button>
    </div>
  </div>
</template>
<style scoped>
:deep(.heat-stop) {
  pointer-events: all;
  stroke-width: 2px;
}
:deep(.nearby-origin) {
  filter: drop-shadow(0 1px 3px #1461bf60);
}
:deep(.meet-origin) {
  display: grid;
  place-items: center;
  background: #147844;
  color: white;
  border: 2px solid white;
  border-radius: 50%;
  font: 800 14px var(--display);
  box-shadow: 0 2px 6px #173d2440;
}
:deep(.meet-origin.from-B) {
  background: #bb3e67;
}
:deep(.meet-path) {
  animation: approach 900ms cubic-bezier(0.22, 0.68, 0.27, 1);
}
@keyframes approach {
  from {
    stroke-dashoffset: 56px;
    opacity: 0.18;
  }
  to {
    stroke-dashoffset: 0;
    opacity: 1;
  }
}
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
.amap-base {
  position: absolute;
  inset: 0;
  pointer-events: none;
}
.traveler {
  position: absolute;
  inset: 0 auto auto 0;
  z-index: 1;
  pointer-events: none;
  will-change: transform;
}
.amap .map-body {
  background: transparent;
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
.local .map-body:not(.regional) {
  background: #edf0ea;
}
:deep(.area-name) {
  color: #4f715d;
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
  border-radius: 20px;
  box-shadow: 0 4px 16px #213c3420;
}
.geo-controls {
  right: 18px;
  top: 16px;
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
.routes :deep(.leaflet-tile-pane) {
  filter: saturate(0.5) brightness(1.04);
}
.routes :deep(.leaflet-preview-pane) {
  opacity: 0.71;
}
.routes :deep(.area-name) {
  font-size: 12px;
}
.focus-area {
  position: absolute;
  z-index: 1;
  top: 12px;
  left: 12px;
  border-radius: 22px;
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 0 11px;
  min-height: 36px;
  font-size: 13px;
  color: var(--brand);
  font-weight: 600;
  background: white;
  box-shadow: 0 3px 12px #213c3420;
}
.focus-area:hover {
  background: var(--soft);
}
:deep(.route-stop) {
  display: grid;
  place-items: center;
  outline-offset: -1px;
}
:deep(.stop-face) {
  position: relative;
  display: grid;
  place-items: center;
  background: var(--brand);
  color: white;
  width: 29px;
  height: 29px;
  border-radius: 50%;
  border: 2px solid white;
  box-shadow: 0 2px 5px #183c3852;
  font-size: 13px;
  font-weight: 700;
  transition:
    box-shadow 0.18s ease,
    transform 0.18s ease;
}
:deep(.stop-face.today) {
  width: 34px;
  height: 34px;
  font-size: 14px;
}
:deep(.stop-face img) {
  width: 100%;
  height: 100%;
  object-fit: cover;
  border-radius: 50%;
  min-width: 0;
  min-height: 0;
}
:deep(.stop-face img + b),
:deep(.stop-face small) {
  position: absolute;
  right: -7px;
  bottom: -3px;
  border: 1.5px solid white;
  background: var(--brand);
  font-size: 11px;
  border-radius: 16px;
  min-width: 18px;
  height: 18px;
  line-height: 15px;
  text-align: center;
  box-shadow: 0 1px 3px #183c3840;
}
:deep(.stop-face small) {
  top: -6px;
  right: -10px;
  bottom: auto;
  background: var(--ink);
  padding: 0 3px;
}
:deep(.stop-face time) {
  position: absolute;
  top: calc(100% + 7px);
  font-size: 11px;
  color: var(--brand-strong);
  padding: 1px 5px;
  background: white;
  border-radius: 6px;
  line-height: 1.45;
  box-shadow: 0 1px 4px #23463d30;
  white-space: nowrap;
}
:deep(.stop-face time.above) {
  bottom: calc(100% + 6px);
  top: auto;
}
:deep(.stop-face.frequent) {
  width: 25px;
  height: 25px;
  font-size: 12px;
}
:deep(.stop-face.all) {
  width: 9px;
  height: 9px;
  border-width: 1.5px;
  background: var(--ink);
}
:deep(.stop-face.all.focused) {
  width: 12px;
  height: 12px;
}
:deep(.stop-face.focused),
:deep(.route-stop:hover .stop-face) {
  box-shadow:
    0 0 0 2px var(--brand),
    0 3px 12px #13372d55;
  transform: scale(1.1);
}
:deep(.stop-face.focused time) {
  color: white;
  background: var(--brand);
}
:deep(.pin-face) {
  --pin: var(--leaf);
  --badge: var(--brand);
  position: relative;
  display: grid;
  place-items: center;
  width: 48px;
  height: 48px;
  border-radius: 50%;
  border: 3px solid white;
  background: var(--badge);
  color: white;
  font-size: 18px;
  font-weight: 800;
  box-shadow:
    0 0 0 2px var(--pin),
    0 5px 12px #19382545;
  transition:
    transform 0.18s ease-out,
    box-shadow 0.18s ease-out;
}
:deep(.pin-face:is(.note, .review):not(:has(img))) {
  font-size: 14px;
  letter-spacing: 0.02em;
}
:deep(.pin-face img) {
  width: 100%;
  height: 100%;
  border-radius: 50%;
  object-fit: cover;
  min-height: 0;
  min-width: 0;
}
:deep(.pin-face:after) {
  content: '';
  position: absolute;
  bottom: -11px;
  width: 0;
  height: 0;
  border: 7px solid transparent;
  border-top: 8px solid var(--pin);
  border-bottom-width: 0;
}
:deep(.pin-face.review) {
  --pin: var(--accent);
  --badge: #c0511a;
}
:deep(.pin-face.question) {
  --pin: #8a72d6;
  --badge: #6c4eb2;
}
:deep(.pin-face.already-read:not(.focused)) {
  --pin-opacity: 0.75;
  filter: saturate(0.55);
  opacity: 0.75;
  box-shadow:
    0 0 0 1px var(--pin),
    0 3px 6px #19382524;
}
:deep(.unread-dot) {
  display: block;
  position: absolute;
  top: -3px;
  left: -4px;
  width: 13px;
  height: 13px;
  box-sizing: border-box;
  border-radius: 50%;
  border: 2px solid white;
  background: var(--pin);
  box-shadow: 0 1px 3px #183c3840;
}
.remaining {
  color: #9e461b;
  font-size: 12px;
}
@media (prefers-reduced-motion: no-preference) {
  /* Keep Leaflet's positioning transform and the selected pin's scale intact. */
  :deep(.pin-arrive) {
    animation: pin-arrive 380ms cubic-bezier(0.22, 0.69, 0.35, 1) backwards;
  }
  :deep(.pin-lift) {
    animation: pin-lift 320ms cubic-bezier(0.22, 0.72, 0.3, 1) var(--lift-delay) backwards;
  }
  :deep(.pin-face.pin-lift::before) {
    content: '';
    pointer-events: none;
    position: absolute;
    inset: -8px;
    border-radius: inherit;
    border: 2px solid var(--pin);
    opacity: 0;
    animation: pin-halo 320ms ease-out var(--lift-delay) backwards;
  }
  :deep(.nearby-origin.locating) {
    transform-box: fill-box;
    transform-origin: center;
    animation: locate 680ms ease-out backwards;
  }
  @keyframes pin-arrive {
    0% {
      opacity: 0;
      scale: 0.42;
      translate: 0 13px;
    }
    42% {
      opacity: var(--pin-opacity, 1);
    }
    54% {
      scale: 1.095;
      translate: 0 -2px;
    }
    78% {
      scale: 0.978;
      translate: 0 1px;
    }
    100% {
      scale: 1;
      translate: 0 0;
    }
  }
  @keyframes pin-lift {
    0% {
      scale: 0.84;
      translate: 0 4px;
    }
    58% {
      scale: 1.045;
      translate: 0 -1px;
    }
    100% {
      scale: 1;
      translate: 0 0;
    }
  }
  @keyframes pin-halo {
    from {
      scale: 1;
      opacity: 0.5;
    }
    to {
      scale: 1.42;
      opacity: 0;
    }
  }
  @keyframes locate {
    from {
      scale: 0.7;
    }
    34% {
      scale: 1.18;
      stroke-opacity: 0.55;
      stroke-width: 10px;
    }
    to {
      scale: 1;
      stroke-opacity: 1;
      stroke-width: 3px;
    }
  }
}
:deep(.pin-face.focused),
:deep(.pin-face:hover) {
  transform: translateY(-5px) scale(1.15);
  box-shadow:
    0 0 0 4px var(--pin),
    0 0 0 7px white,
    0 7px 18px #213e2c59;
}
:deep(.pin-face.focused:after) {
  bottom: -14px;
}
:deep(.pin-face.oriented) {
  transform: scale(1);
}
:deep(.pin-face.oriented.small) {
  transform: scale(0.79);
}
:deep(.pin-face.oriented.focused) {
  transform: scale(1.13);
}
:deep(.pin-face.oriented.small.focused) {
  transform: scale(1.02);
}
:deep(.pin-face.oriented:after) {
  top: calc(50% - 4px);
  left: calc(50% - 7px);
  bottom: auto;
  transform: rotate(var(--bearing)) translateY(28px);
}
:deep(.pin-face.oriented.focused:after) {
  transform: rotate(var(--bearing)) translateY(31px);
}
:deep(.pin-face b) {
  position: absolute;
  top: -7px;
  right: -7px;
  background: var(--badge);
  border: 2px solid white;
  border-radius: 20px;
  font-size: 13px;
  font-weight: 900;
  min-width: 23px;
  padding-inline: 3px;
  text-align: center;
  line-height: 19px;
}
:deep(.place-tag) {
  background: var(--ink);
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
  border-top-color: var(--ink);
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
    transform: translateY(4px) scale(0.79);
  }
  :deep(.pin-face.focused) {
    transform: translateY(-3px) scale(1.03);
  }
  .geo-controls {
    right: 12px;
    top: 12px;
  }
  .geo-controls button {
    width: 38px;
    height: 38px;
  }
}
.pin-preview {
  position: absolute;
  z-index: 2;
  background: #fff;
  box-shadow:
    0 6px 22px #1838302b,
    0 1px 5px #13372920;
  border-radius: 19px;
  animation: appear 0.23s cubic-bezier(0.18, 0.74, 0.27, 1) 45ms backwards;
  display: grid;
  gap: 4px;
  padding: 10px 12px;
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
.pin-preview.compact {
  padding: 9px 10px;
  border-radius: 16px;
  grid-template-columns: minmax(0, 1fr) auto;
}
.compact .pin-author {
  grid-row: 1;
  grid-column: 2;
  gap: 4px;
  max-width: 5.2em;
}
.compact .post-link {
  grid-column: 1 / -1;
}
.compact .cluster {
  padding-block: 2px;
  bottom: 6px;
}
.pin-preview:not(.compact):has(.cluster) .pin-author,
.pin-preview.compact:has(.cluster) .post-link {
  padding-right: 68px;
}
.cluster {
  position: absolute;
  z-index: 2;
  bottom: 5px;
  right: 6px;
  color: var(--brand);
  font-size: 12px;
  padding: 4px 8px;
  font-weight: 700;
  border-radius: 18px;
  background: var(--soft);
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
  border: 2px solid var(--brand);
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
  background: var(--brand);
}
@keyframes appear {
  from {
    opacity: 0;
    transform: translateY(5px) scale(0.975);
  }
}
</style>
