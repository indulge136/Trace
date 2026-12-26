import type { components } from '../../../contracts/schema'
import type { FeedRecord } from '@/types'

export type FootprintData = components['schemas']['RouteMap']
export type RoutePoint = components['schemas']['RoutePoint']
export type RouteMode = 'today' | 'frequent' | 'all'
export type RouteStop = RoutePoint & { order: number; visitDays: number }
export interface Leg {
  from: RoutePoint
  to: RoutePoint
  count: number
  color: string
  width: number
  lane: number
  lanes: number
}
export interface Trail {
  mode: RouteMode
  points: RoutePoint[]
  stops: RouteStop[]
  legs: Leg[]
  dayCount: number
}

// Use the completed day's lane numbers even while revealing a single leg. Otherwise
// an outbound arc jumps sideways as soon as the return trip is revealed.
export function trailThrough(trail: Trail, arrived: Set<string>): Trail {
  const points = trail.points.filter((p) => arrived.has(p.id))
  return {
    mode: trail.mode,
    points,
    stops: trail.stops.filter((p) => arrived.has(p.id)),
    legs: trail.legs.filter((leg) => arrived.has(leg.from.id) && arrived.has(leg.to.id)),
    dayCount: new Set(points.map((p) => p.occurred_at.slice(0, 10))).size,
  }
}

export const frequencyColors = ['#097c86', '#7253bf', '#cf571e']
const dayColors = ['#168545', '#7854bf', '#c85e24', '#2266ac', '#ba4678', '#648328', '#88622f']

export function buildDayTrail(records: FeedRecord[], segments: string[][]) {
  const points = records.flatMap((r) => {
    const p = r.place
    if (!p || p.kind !== 'place' || p.lat == null || p.lon == null) return []
    return [
      {
        id: r.id,
        place_id: p.id,
        name: p.name,
        lat: p.lat,
        lon: p.lon,
        occurred_at: r.occurred_at,
        media_id: r.media_ids[0] ?? null,
        body: r.body,
        reactions: r.my_reaction
          ? [r.my_reaction]
          : (r.recipients ?? []).flatMap((user) => user.reaction ?? []),
      },
    ]
  })
  return buildTrail({ points, segments }, 'today')
}

export function buildTrail(data: Pick<FootprintData, 'points' | 'segments'>, mode: RouteMode): Trail {
  const days = new Map<string, Set<string>>()
  for (const point of data.points) {
    const dates = days.get(point.place_id) ?? new Set<string>()
    dates.add(point.occurred_at.slice(0, 10))
    days.set(point.place_id, dates)
  }
  const points = data.points.filter((point) => mode !== 'frequent' || days.get(point.place_id)!.size >= 2)
  const byId = new Map(points.map((point) => [point.id, point]))
  const stops = new Map<string, RouteStop>()
  const dates = new Map<string, number>()
  for (const [index, point] of points.entries()) {
    const day = point.occurred_at.slice(0, 10)
    if (!dates.has(day)) dates.set(day, dates.size)
    // Multi-day pins represent one place. Keep all the underlying records for browsing.
    stops.set(mode === 'today' ? point.id : point.place_id, {
      ...point,
      order: index + 1,
      visitDays: days.get(point.place_id)!.size,
    })
  }
  const legs: Leg[] = []
  const merged = new Map<string, Leg>()
  const parallels = new Map<string, Leg[]>()
  for (const segment of data.segments) {
    let previous: RoutePoint | undefined
    for (const id of segment) {
      const point = byId.get(id)
      if (!point) continue
      const from = previous
      previous = point
      if (!from || (from.lat === point.lat && from.lon === point.lon)) continue
      const direction = from.place_id + '>' + point.place_id
      const existing = merged.get(direction)
      if (existing) {
        existing.count++
        continue
      }
      const dayIndex = dates.get(from.occurred_at.slice(0, 10))!
      const leg: Leg = {
        from,
        to: point,
        count: 1,
        color: mode === 'all' ? dayColors[dayIndex % dayColors.length] : '#168545',
        width: mode === 'all' ? 1.65 : 3.6,
        lane: 0,
        lanes: 1,
      }
      legs.push(leg)
      if (mode === 'frequent') merged.set(direction, leg)
      // Opposite directions use the same bundle so a return journey gets its own arc.
      const pair = [from.place_id, point.place_id].sort().join(':')
      const bundle = parallels.get(pair) ?? []
      bundle.push(leg)
      parallels.set(pair, bundle)
    }
  }
  for (const bundle of parallels.values()) {
    for (const [lane, leg] of bundle.entries()) {
      leg.lane = lane
      leg.lanes = bundle.length
      if (mode === 'frequent') {
        const level = Math.min(leg.count, 3) - 1
        leg.color = frequencyColors[level]
        leg.width = 2.5 + level * 0.9
      }
    }
  }
  return { mode, points, stops: [...stops.values()], legs, dayCount: dates.size }
}
