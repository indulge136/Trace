import * as L from 'leaflet'
import type { Trail } from '@/components/footprints'
import { bend } from '@/components/routeLayer'
import { asPng, crop, themes } from './poster'

type Ink = (typeof themes)[number]
type Paper = CanvasRenderingContext2D
export interface DayTicket {
  day: string
  caption: string
  theme: number
  photos: HTMLImageElement[]
  trail?: Trail
  times: string[]
  places: number
  photoCount: number
}
const face = 'Nunito, "PingFang SC", "Microsoft YaHei", sans-serif'
const weekdays = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六']

function circle(ctx: Paper, x: number, y: number, radius: number, fill: string) {
  ctx.beginPath()
  ctx.arc(x, y, radius, 0, 2 * Math.PI)
  ctx.fillStyle = fill
  ctx.fill()
}

function drawPath(ctx: Paper, trail: Trail, colors: Ink, height: number) {
  // Project the day's actual stops into an unlabelled box. The PNG contains
  // the route shape only, with no map tiles, place names or coordinates.
  const points = new Map(
    trail.stops.map((stop) => [stop.id, L.CRS.EPSG3857.latLngToPoint(L.latLng(stop.lat, stop.lon), 18)]),
  )
  const bounds = L.bounds([...points.values()])
  const size = bounds.getSize()
  const scale = Math.min(680 / Math.max(size.x, 1), (height - 138) / Math.max(size.y, 1))
  const center = bounds.getCenter()
  for (const [id, point] of points)
    points.set(
      id,
      point
        .subtract(center)
        .multiplyBy(scale)
        .add([540, height / 2]),
    )
  ctx.lineCap = 'round'
  ctx.lineWidth = 10
  ctx.strokeStyle = colors.accent
  for (const leg of trail.legs) {
    const a = points.get(leg.from.id)!
    const b = points.get(leg.to.id)!
    const distance = a.distanceTo(b)
    if (!distance) continue
    const normal = L.point(a.y - b.y, b.x - a.x).divideBy(distance)
    const control = a
      .add(b)
      .divideBy(2)
      .add(normal.multiplyBy(2 * bend(leg, distance)))
    ctx.beginPath()
    ctx.moveTo(a.x, a.y)
    ctx.quadraticCurveTo(control.x, control.y, b.x, b.y)
    ctx.stroke()
  }
  for (const { x, y } of points.values()) {
    circle(ctx, x, y, 18, colors.accent)
    circle(ctx, x, y, 9, colors.paper)
  }
  const first = points.get(trail.points[0].id)!
  const last = points.get(trail.points[trail.points.length - 1].id)!
  const loop = trail.points[0].place_id === trail.points[trail.points.length - 1].place_id
  ctx.textAlign = 'center'
  ctx.font = '900 32px ' + face
  function label(point: L.Point, word: string) {
    circle(ctx, point.x, point.y, word.length > 1 ? 54 : 42, colors.ink)
    ctx.fillStyle = colors.paper
    ctx.fillText(word, point.x, point.y + 11)
  }
  if (!loop && first.distanceTo(last) >= 90) label(first, '起')
  label(last, loop ? '起终' : '终')
}

function drawDial(ctx: Paper, times: string[], colors: Ink, height: number) {
  const compact = height < 500
  const radius = compact ? 122 : 288
  const x = compact ? 350 : 540
  const y = height / 2
  const point = (minutes: number, r: number) => {
    const angle = (minutes / 720) * Math.PI
    return { x: x + Math.sin(angle) * r, y: y - Math.cos(angle) * r }
  }
  circle(ctx, x, y, radius + 24, colors.paper)
  circle(ctx, x, y, radius, colors.accent + '16')
  ctx.textAlign = 'center'
  ctx.font = '800 ' + (compact ? 29 : 35) + 'px ' + face
  ctx.lineCap = 'round'
  for (let hour = 0; hour < 24; hour++) {
    const major = hour % 6 === 0
    const inner = point(hour * 60, radius - (major ? 17 : 8))
    const outer = point(hour * 60, radius + 5)
    ctx.beginPath()
    ctx.moveTo(inner.x, inner.y)
    ctx.lineTo(outer.x, outer.y)
    ctx.strokeStyle = colors.accent
    ctx.lineWidth = major ? 6 : 3
    ctx.stroke()
    if (major) {
      const label = point(hour * 60, radius + 42)
      ctx.fillStyle = colors.ink
      ctx.fillText(String(hour), label.x, label.y + 10)
    }
  }
  for (const time of times) {
    const [hour, minute] = time.split(':').map(Number)
    const stop = point(hour * 60 + minute, radius)
    circle(ctx, stop.x, stop.y, compact ? 15 : 21, colors.paper)
    circle(ctx, stop.x, stop.y, compact ? 11 : 17, colors.accent)
  }
  const first = times[0]
  const last = times[times.length - 1]
  const single = first === last
  const textX = compact ? 762 : x
  ctx.fillStyle = colors.accent
  ctx.font = '750 32px ' + face
  ctx.fillText(single ? '记录时刻' : '首条与末条', textX, y - (single ? 46 : 100))
  ctx.fillStyle = colors.ink
  ctx.font = '1000 ' + (single ? 95 : 76) + 'px ' + face
  ctx.fillText(first, textX, y + (single ? 59 : -8))
  if (!single) ctx.fillText(last, textX, y + 106)
}

function strip(ctx: Paper, photos: HTMLImageElement[]) {
  const width = (856 - (photos.length - 1) * 14) / photos.length
  ctx.save()
  ctx.translate(540, 903)
  ctx.rotate(-0.024)
  ctx.shadowColor = '#0f1d1933'
  ctx.shadowBlur = 18
  ctx.shadowOffsetY = 12
  ctx.fillStyle = '#ffffff'
  ctx.fillRect(-447, -177, 894, 354)
  ctx.shadowColor = 'transparent'
  photos.forEach((image, index) => crop(ctx, image, -428 + index * (width + 14), -158, width, 316))
  ctx.restore()
}

export async function drawDayTicket(data: DayTicket) {
  const canvas = document.createElement('canvas')
  canvas.width = 1080
  canvas.height = 1440
  const ctx = canvas.getContext('2d')!
  const colors = themes[data.theme]
  const weekday = weekdays[new Date(data.day).getUTCDay()]
  const day = data.day.replaceAll('-', '.')
  const title = data.caption.trim() || day + '  ' + weekday
  const border = data.theme === 2 ? '#09182a' : colors.accent
  ctx.fillStyle = border
  ctx.fillRect(0, 0, 1080, 1440)
  ctx.beginPath()
  ctx.roundRect(46, 46, 988, 1348, 42)
  ctx.fillStyle = colors.paper
  ctx.fill()
  ctx.fillStyle = colors.accent
  ctx.font = '1000 60px ' + face
  ctx.fillText('Trace', 104, 151)
  ctx.textAlign = 'right'
  ctx.font = '750 36px ' + face
  ctx.fillText(data.caption.trim() ? day + '  ' + weekday : '足迹票根', 974, 144)
  ctx.textAlign = 'left'
  ctx.font = '1000 80px ' + face
  ctx.fillStyle = colors.tape
  ctx.save()
  ctx.translate(100, 262)
  ctx.rotate(-0.021)
  ctx.fillRect(0, 0, Math.min(ctx.measureText(title).width, 878), 24)
  ctx.restore()
  ctx.fillStyle = colors.ink
  ctx.fillText(title, 104, 275, 872)

  const height = data.photos.length ? 376 : 750
  ctx.save()
  ctx.translate(0, 326)
  for (let y = 10; y < height; y += 26) {
    for (let x = 112; x <= 975; x += 26) circle(ctx, x, y, 2.6, colors.accent + '40')
  }
  if (data.trail?.legs.length) drawPath(ctx, data.trail, colors, height)
  else drawDial(ctx, data.times, colors, height)
  ctx.restore()
  if (data.photos.length) strip(ctx, data.photos)

  circle(ctx, 46, 1140, 31, border)
  circle(ctx, 1034, 1140, 31, border)
  ctx.strokeStyle = colors.accent + '80'
  ctx.lineWidth = 3
  ctx.setLineDash([12, 14])
  ctx.beginPath()
  ctx.moveTo(93, 1140)
  ctx.lineTo(987, 1140)
  ctx.stroke()
  const stats: [number, string][] = [[data.times.length, '足迹']]
  if (data.places) stats.push([data.places, '地点'])
  if (data.photoCount) stats.push([data.photoCount, '照片'])
  ctx.textAlign = 'center'
  for (const [index, [value, label]] of stats.entries()) {
    const x = 540 + (index - (stats.length - 1) / 2) * (948 / stats.length)
    ctx.fillStyle = colors.ink
    ctx.font = '1000 88px ' + face
    ctx.fillText(String(value), x, 1264, 275)
    ctx.fillStyle = colors.accent
    ctx.font = '750 34px ' + face
    ctx.fillText(label, x, 1330)
  }
  return asPng(canvas)
}
