import * as L from 'leaflet'
import { h, render } from 'vue'
import { reactionIcon } from './reactions'
import './reactionPins.css'
import type { Leg, RouteMode, RouteStop, Trail } from './footprints'
import { mediaUrl } from '@/api/client'

// Offset the midpoint along the normal. Seed it from the stops so a zoom or selection
// keeps the same curve. Returns run in a separate lane, even when the endpoints swap.
export function bend(leg: Leg, distance: number) {
  const seed = leg.from.lat * 971 + leg.to.lon * 733
  const variation = Math.sin(seed)
  if (leg.lanes === 1) {
    const sign = variation < 0 ? -1 : 1
    return sign * Math.min(34, distance * (0.105 + Math.abs(variation) * 0.055))
  }
  const lane = Math.floor(leg.lane / 2) + 1
  const levels = Math.ceil(leg.lanes / 2)
  const spread = Math.min(44, Math.max(10, distance * 0.42), levels * 12)
  const direction = leg.from.place_id < leg.to.place_id ? 1 : -1
  return (direction * (leg.lane % 2 === 0 ? 1 : -1) * spread * lane) / levels
}

const svgNS = 'http://www.w3.org/2000/svg'
function path(attributes: Record<string, string | number>) {
  const element = document.createElementNS(svgNS, 'path')
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, String(value))
  return element
}

export function drawRoutes(map: L.Map, layer: L.LayerGroup, trail: Trail, incoming?: Leg) {
  if (!trail.legs.length && !incoming) return
  let extend: ((progress: number) => L.LatLng) | undefined
  const positions = new Map(trail.stops.map((stop) => [stop.place_id, map.project([stop.lat, stop.lon])]))
  if (incoming) positions.set(incoming.to.place_id, map.project([incoming.to.lat, incoming.to.lon]))
  const box = L.bounds([...positions.values()])
  const origin = box.getTopLeft().subtract([52, 52])
  const corner = box.getBottomRight().add([52, 52])
  const size = corner.subtract(origin)
  const svg = document.createElementNS(svgNS, 'svg')
  svg.setAttribute('viewBox', `0 0 ${size.x} ${size.y}`)
  svg.setAttribute('preserveAspectRatio', 'none')
  svg.setAttribute('aria-hidden', 'true')
  svg.style.pointerEvents = 'none'
  const arrows = document.createElementNS(svgNS, 'g')
  const all = trail.mode === 'all'
  let previousTip: L.Point | undefined
  for (const leg of incoming ? [...trail.legs, incoming] : trail.legs) {
    const start = positions.get(leg.from.place_id)!.subtract(origin)
    const end = positions.get(leg.to.place_id)!.subtract(origin)
    const delta = end.subtract(start)
    const length = start.distanceTo(end)
    if (!length) continue
    const normal = L.point(-delta.y, delta.x).divideBy(length)
    const middle = start.add(end).divideBy(2)
    let offset = normal.multiplyBy(bend(leg, length))
    // On a sharp turn two consecutive arrows can land on top of each other.
    // Keep the separate lanes for repeated journeys intact.
    if (
      trail.mode === 'today' &&
      leg.lanes === 1 &&
      previousTip &&
      previousTip.distanceTo(middle.add(offset)) < 22
    ) {
      offset = offset.multiplyBy(-1)
    }
    const control = middle.add(offset.multiplyBy(2))
    const curve = `M${start.x},${start.y} Q${control.x},${control.y} ${end.x},${end.y}`
    // A light casing keeps the direction legible over roads. Multi-day traces stay fine.
    const casing = all
      ? null
      : path({
          d: curve,
          fill: 'none',
          stroke: '#fff',
          'stroke-width': leg.width + 3,
          opacity: 0.85,
        })
    if (casing) svg.append(casing)
    const line = path({
      class: 'route-line',
      d: curve,
      fill: 'none',
      stroke: leg.color,
      'stroke-width': leg.width,
      opacity: all ? 0.94 : 1,
    })
    svg.append(line)
    // The tangent of a quadratic Bézier at t=1/2 is parallel to its endpoint chord.
    const tip = middle.add(offset)
    previousTip = tip
    const degrees = (Math.atan2(delta.y, delta.x) * 180) / Math.PI
    const scale = Math.min(all ? 0.73 : 1, length / 45)
    const arrow = path({
      class: 'route-direction',
      d: 'M-6 -6 L7 0 L-6 6 L-3 0 Z',
      fill: leg.color,
      stroke: '#fff',
      'stroke-width': 1.4,
      'stroke-linejoin': 'round',
      transform: `translate(${tip.x} ${tip.y}) rotate(${degrees}) scale(${scale})`,
    })
    arrows.append(arrow)
    if (leg === incoming) {
      const zoom = map.getZoom()
      line.classList.add('extending')
      // Split the same projected quadratic at t. The path and the walker's feet always
      // share the tip, even while the camera zooms or changes its projection.
      extend = (t) => {
        const left = start.multiplyBy(1 - t).add(control.multiplyBy(t))
        const right = control.multiplyBy(1 - t).add(end.multiplyBy(t))
        const head = left.multiplyBy(1 - t).add(right.multiplyBy(t))
        const part = `M${start.x},${start.y} Q${left.x},${left.y} ${head.x},${head.y}`
        line.setAttribute('d', part)
        casing?.setAttribute('d', part)
        arrow.style.display = t < 0.6 ? 'none' : ''
        return map.unproject(origin.add(head), zoom)
      }
      extend(0)
    }
  }
  svg.append(arrows)
  L.svgOverlay(svg, L.latLngBounds(map.unproject(origin), map.unproject(corner))).addTo(layer)
  return extend
}

export function stopIcon(
  stop: RouteStop,
  mode: RouteMode,
  active: boolean,
  grouped: number,
  timePosition: 'above' | 'below' | undefined,
) {
  const face = document.createElement('span')
  face.className = 'stop-face ' + mode + (active ? ' focused' : '')
  if (mode === 'today') {
    if (stop.media_id) {
      const photo = new Image()
      photo.alt = ''
      photo.src = mediaUrl(stop.media_id, true)
      face.append(photo)
    }
    const order = document.createElement('b')
    order.textContent = String(stop.order)
    face.append(order)
    const reaction = stop.reactions?.at(-1)
    if (reaction && reactionIcon[reaction]) {
      const mark = document.createElement('span')
      mark.className = 'stop-reaction ' + reaction
      render(h(reactionIcon[reaction], { size: 14, 'aria-hidden': true }), mark)
      face.append(mark)
    }
    if (timePosition) {
      const time = document.createElement('time')
      time.className = timePosition
      time.textContent = stop.occurred_at.slice(11, 16)
      face.append(time)
    }
  } else if (mode === 'frequent') face.textContent = String(stop.visitDays)
  if (grouped > 1 && mode === 'today') {
    const badge = document.createElement('small')
    badge.textContent = '+' + (grouped - 1)
    face.append(badge)
  }
  const size = mode === 'all' ? 22 : mode === 'frequent' ? 32 : 44
  return L.divIcon({
    className: 'trace-pin route-stop',
    html: face,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
  })
}
