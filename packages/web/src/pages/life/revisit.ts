import { dayLength, dayOf, type Entry, type Spot } from './journal'

export interface VisitFrame {
  photo: string
  day: string
  entry: Entry
}
export interface Revisit {
  place: Spot
  photos: VisitFrame[]
  earlier: VisitFrame
  later: VisitFrame
}

export function dayGap(a: VisitFrame, b: VisitFrame) {
  return Math.abs(Date.parse(a.day) - Date.parse(b.day)) / dayLength
}

// Entries are in descending order by the local day of the original visit.
// Two pictures in the same post, or in two nearby stores, never form a revisit.
export function revisit(place: Spot, focus?: string, reference?: string): Revisit | undefined {
  const photos = place.entries.flatMap((entry) =>
    entry.media_ids.map((photo) => ({ photo, day: dayOf(entry), entry })),
  )
  if (!photos.length) return
  const newest = photos[0]
  const current = focus && photos.find((frame) => frame.entry.id === focus)
  const prior = reference && photos.find((frame) => frame.photo === reference)
  if (current && prior && prior.day < current.day) {
    return { place, photos, earlier: prior, later: current }
  }
  const earliestDay = photos[photos.length - 1].day
  const first = photos.find((frame) => frame.day === earliestDay) || newest
  const earlier = current && (current.day !== newest.day || earliestDay === newest.day) ? current : first
  const later = current && current.day === newest.day ? current : newest
  return { place, photos, earlier, later }
}

export function reshoot(frame: VisitFrame) {
  return {
    path: '/record',
    query: {
      node_id: frame.entry.place!.id,
      revisit: frame.entry.id,
      frame: frame.entry.media_ids.indexOf(frame.photo).toString(),
    },
  }
}
