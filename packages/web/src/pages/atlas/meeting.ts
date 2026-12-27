import type { Point } from '@/api/maps'
import type { FeedRecord, Place } from '@/types'
import { distance } from '../records/capture'
import type { Spot } from './state'

export interface Landmark extends Point {
  id: string
  name: string
}
export interface Site extends Landmark {
  publicId?: string
  spot?: Spot
  photo?: string
}
export interface PlaceResult extends Place {
  cover?: FeedRecord | null
}
export type Origins = [Landmark, Landmark]
export type Source = 'place' | 'review' | 'saved'

export function landmark(place: Pick<Place, 'id' | 'name' | 'lat' | 'lon'>): Landmark | undefined {
  if (place.lat == null || place.lon == null) return
  return { id: place.id, name: place.name, lat: place.lat, lon: place.lon }
}

// Use the midpoint of the short arc, including for places across the date line.
// Only the search circle is needed by discovery, never the two departures.
export function searchArea([a, b]: Origins, expanded: boolean) {
  const rad = Math.PI / 180
  const startLat = a.lat * rad
  const endLat = b.lat * rad
  const lonDelta = (b.lon - a.lon) * rad
  const north = Math.sin(startLat) + Math.sin(endLat)
  const forward = Math.cos(startLat) + Math.cos(endLat) * Math.cos(lonDelta)
  const east = Math.cos(endLat) * Math.sin(lonDelta)
  const lat = Math.atan2(north, Math.hypot(forward, east)) / rad
  const lon = a.lon + Math.atan2(east, forward) / rad
  const span = Math.max(2500, distance(a, b) * 0.7)
  return {
    center: { lat, lon: ((lon + 540) % 360) - 180 },
    radius_m: Math.min(250000, Math.round(span * (expanded ? 3 : 1))),
  }
}

export function rankSites(sites: Site[], [a, b]: Origins, percent: number) {
  // Minimise the longer journey, weighted by the chosen share of the distance.
  // At 50% this favours balance without sending both people on a long detour.
  const ratio = percent / 100
  return sites
    .map((site) => {
      const mine = Math.round(distance(a, site))
      const theirs = Math.round(distance(b, site))
      const score = Math.max(mine / ratio, theirs / (1 - ratio))
      return { site, mine, theirs, score }
    })
    .sort(
      (left, right) =>
        left.score - right.score ||
        left.mine + left.theirs - right.mine - right.theirs ||
        left.site.id.localeCompare(right.site.id),
    )
}
