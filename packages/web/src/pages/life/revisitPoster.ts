import { asPng, crop, decodePhoto } from './poster'
import { dayGap, type VisitFrame } from './revisit'

export interface RevisitCard {
  frames: VisitFrame[]
  location: string
  caption: string
}

export async function printRevisit({ frames, location, caption }: RevisitCard) {
  const images = await Promise.all(frames.map((frame) => decodePhoto(frame.photo)))
  await document.fonts.ready
  const ratios = images.map((image) => image.naturalHeight / image.naturalWidth)
  const portraits = ratios.every((ratio) => ratio >= 0.95)
  const width = portraits ? 658 : 984
  const height = portraits ? Math.round(width * Math.min(1.5, Math.max(...ratios))) : 738
  const canvas = document.createElement('canvas')
  canvas.width = portraits ? 1440 : 1080
  canvas.height = 145 + (portraits ? height : height * 2 + 18) + (caption ? 132 : 54)
  const ctx = canvas.getContext('2d')!
  const font = '"Nunito", "Microsoft YaHei", "PingFang SC", sans-serif'
  ctx.fillStyle = '#fbf7e9'
  ctx.fillRect(0, 0, canvas.width, canvas.height)
  ctx.fillStyle = '#117146'
  ctx.font = '900 37px ' + font
  ctx.fillText('Trace', 48, 91)
  ctx.fillStyle = '#1c382c'
  ctx.font = '700 38px ' + font
  let title = location || '老地方'
  if (ctx.measureText(title).width > canvas.width - 605) {
    const chars = Array.from(title)
    while (ctx.measureText(chars.join('') + '…').width > canvas.width - 605) chars.pop()
    title = chars.join('') + '…'
  }
  ctx.fillText(title, 199, 91)
  const gap = '相隔 ' + dayGap(frames[0], frames[1]) + ' 天'
  ctx.font = '800 34px ' + font
  ctx.textAlign = 'right'
  ctx.strokeStyle = '#ffdd76'
  ctx.lineCap = 'round'
  ctx.lineWidth = 18
  ctx.beginPath()
  ctx.moveTo(canvas.width - 57 - ctx.measureText(gap).width, 94)
  ctx.lineTo(canvas.width - 45, 85)
  ctx.stroke()
  ctx.fillText(gap, canvas.width - 48, 91)
  ctx.textAlign = 'left'
  for (const [i, image] of images.entries()) {
    const x = 48 + (portraits ? i * (width + 28) : 0)
    const y = 145 + (portraits ? 0 : i * (height + 18))
    ctx.save()
    ctx.beginPath()
    ctx.roundRect(x, y, width, height, 18)
    ctx.clip()
    crop(ctx, image, x, y, width, height)
    ctx.fillStyle = '#14281fc7'
    ctx.beginPath()
    ctx.roundRect(x + 21, y + height - 82, 248, 58, 11)
    ctx.fill()
    ctx.fillStyle = '#fffef2'
    ctx.font = '600 32px "IBM Plex Mono", monospace'
    ctx.fillText(frames[i].day.replaceAll('-', '.'), x + 44, y + height - 41, 202)
    ctx.restore()
  }
  if (caption) {
    ctx.fillStyle = '#244232'
    ctx.font = '550 40px ' + font
    ctx.textAlign = 'center'
    ctx.fillText(caption, canvas.width / 2, canvas.height - 51, canvas.width - 116)
  }
  return asPng(canvas)
}
