import { point, type Point } from 'leaflet'

interface Placement {
  offset: Point
  bearing: number
}

// Headings start directly above the actual coordinate, then fan out on either side.
const headings = [0, 45, -45, 90, -90, 135, -135, 180]

export function nearbyPins<T extends { id: string }>(
  candidates: T[],
  pixels: Map<string, Point>,
  size: Point,
  origin: Point,
  active: string | undefined,
  limit: number,
) {
  const compact = size.x < 600 || size.y < 390
  const gap = compact ? 47 : 58
  const edge = compact ? 26 : 32
  const placements = new Map<string, Placement>()
  const groups: T[][] = []
  const centers: Point[] = []
  const pending: T[] = []

  // Leave room for the two control rails, map credits and blue location dot.
  function available(center: Point) {
    const { x, y } = center
    if (x < edge || y < edge || x > size.x - edge || y > size.y - edge - 10) return false
    if ((x < 78 && y < 125) || (x > size.x - 78 && y < 160)) return false
    return (
      center.distanceTo(origin) >= edge &&
      centers.every((other, i) => center.distanceTo(other) >= gap + (groups[i][0].id === active ? 9 : 0))
    )
  }

  // Feed order gives the selected record first choice. Rotate just the pin
  // around its tip, keeping the geographic position fixed at every zoom.
  for (const item of candidates) {
    const tip = pixels.get(item.id)!
    const close = groups.some(([first]) => pixels.get(first.id)!.distanceTo(tip) < edge)
    if (groups.length < limit && !close) {
      const radius = (compact ? 27 : 32) + (item.id === active ? 7 : 0)
      for (const bearing of headings) {
        const radians = (bearing * Math.PI) / 180
        const offset = point(Math.sin(radians), -Math.cos(radians)).multiplyBy(radius).round()
        const center = tip.add(offset)
        if (!available(center)) continue
        groups.push([item])
        centers.push(center)
        placements.set(item.id, { offset, bearing })
        break
      }
    }
    if (!placements.has(item.id)) pending.push(item)
  }

  // Assign after layout so the first pin cannot absorb a whole neighbourhood.
  for (const item of pending) {
    const tip = pixels.get(item.id)!
    let nearest: T[] | undefined
    let distance = gap * 1.5
    for (const group of groups) {
      const next = pixels.get(group[0].id)!.distanceTo(tip)
      if (next < distance) {
        nearest = group
        distance = next
      }
    }
    nearest?.push(item)
  }
  return { groups, placements, compact }
}
