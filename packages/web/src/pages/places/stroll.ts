import type { DiscoveryPost, FeedRecord, Place } from '@/types'

export interface WalkStop extends FeedRecord {
  place: Place & { lat: number; lon: number }
}

// Use only positions the author actually shared, never a private location ID.
export function canVisit(row: DiscoveryPost): row is WalkStop {
  return (
    row.kind !== 'question' &&
    row.visibility === 'public' &&
    !row.expired &&
    row.place?.kind === 'place' &&
    row.place.lat != null &&
    row.place.lon != null
  )
}

export function chooseStops(candidates: WalkStop[], previous: string[], read: (row: WalkStop) => boolean) {
  const authors = new Set<string>()
  const places = new Set<string>()
  const selected: string[] = []
  const remaining = candidates.map((row) => ({
    row,
    rank: Math.random() + (read(row) ? 1 : 0) + (previous.includes(row.id) ? 4 : 0),
  }))
  // Prefer a new author and place, relaxing both when a small area has only one.
  while (selected.length < 5 && remaining.length) {
    let best = 0
    let lowest = Infinity
    remaining.forEach(({ row, rank }, i) => {
      const score = rank + Number(authors.has(row.author.id)) + 1.5 * Number(places.has(row.place.id))
      if (score < lowest) {
        lowest = score
        best = i
      }
    })
    const [{ row }] = remaining.splice(best, 1)
    selected.push(row.id)
    authors.add(row.author.id)
    places.add(row.place.id)
  }
  if (previous[0] === selected[0] && selected.length > 1) selected.push(selected.shift()!)
  return selected
}
