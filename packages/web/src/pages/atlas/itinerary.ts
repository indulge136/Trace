import type { Plan, Spot, Stop } from './state'

interface Mapped<T> {
  entry: T
  spot: Spot
  lat: number
  lon: number
}

// Each trip starts a new line. Preserve breaks at missing coordinates, day changes and intercity journeys.
export function itinerary<T extends Plan | Stop>(trips: T[][], places: Record<string, Spot>) {
  const paths: Mapped<T>[][] = []
  let missing = 0
  for (const trip of trips) {
    let previous: Mapped<T> | undefined
    for (const entry of trip) {
      const spot = places[entry.place_id]
      if (spot?.lat == null || spot.lon == null) {
        previous = undefined
        missing++
        continue
      }
      const { lat, lon } = spot
      const distant =
        previous &&
        Math.hypot(
          (previous.lat - lat) * 111,
          (previous.lon - lon) * 111 * Math.cos(((previous.lat + lat) * Math.PI) / 360),
        ) > 50
      if (
        !previous ||
        previous.entry.day !== entry.day ||
        distant ||
        (spot.city && previous.spot.city && spot.city !== previous.spot.city)
      ) {
        paths.push([])
      }
      previous = { entry, spot, lat, lon }
      paths.at(-1)!.push(previous)
    }
  }
  return { paths, points: paths.flat(), missing }
}
