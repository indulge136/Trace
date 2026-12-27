import { asPng, crop, decodePhoto } from '../life/poster'
import type { Duet } from './state'

// Captions and display names can contain CJK text, emoji and unbroken strings.
function lines(ctx: CanvasRenderingContext2D, value: string, width: number) {
  const result: string[] = []
  let line = ''
  for (const char of value.trim().replace(/\s+/g, ' ')) {
    if (line && ctx.measureText(line + char).width > width) {
      result.push(line)
      line = ''
    }
    line += char
  }
  if (line) result.push(line)
  return result
}

export async function drawDuet(page: Duet, authors: string[], date: string) {
  const images = await Promise.all(page.frames.map((frame) => decodePhoto(frame.photo)))
  await document.fonts.ready
  const canvas = document.createElement('canvas')
  canvas.width = 1440
  const ctx = canvas.getContext('2d')!
  const font = (size: number, weight = 600) => {
    ctx.font = weight + ' ' + size + 'px "Microsoft YaHei", "PingFang SC", sans-serif'
  }
  font(66, 750)
  const prompt = lines(ctx, page.prompt, 1288)
  font(35, 500)
  const captions = page.frames.map((frame) => lines(ctx, frame.caption, 604))
  const top = 173 + prompt.length * 85
  const photos = top + 650
  canvas.height = photos + 202 + Math.max(...captions.map((c) => c.length)) * 52
  ctx.fillStyle = '#fffcf4'
  ctx.fillRect(0, 0, canvas.width, canvas.height)
  ctx.fillStyle = '#0e7547'
  font(34, 700)
  ctx.fillText('Trace   /   同题一拍', 72, 90)
  ctx.textAlign = 'right'
  font(32, 550)
  ctx.fillStyle = '#557264'
  ctx.fillText(date, 1368, 90)
  ctx.textAlign = 'left'
  ctx.fillStyle = '#173a2c'
  font(66, 750)
  prompt.forEach((line, i) => ctx.fillText(line, 72, 184 + i * 85))
  for (const [index, image] of images.entries()) {
    const x = 72 + index * 660
    ctx.save()
    ctx.beginPath()
    ctx.roundRect(x, top, 636, 636, 25)
    ctx.clip()
    crop(ctx, image, x, top, 636, 636)
    ctx.restore()
    font(41, 700)
    ctx.fillStyle = '#145d40'
    ctx.fillText(authors[index], x + 6, photos + 51, 610)
    font(35, 500)
    ctx.fillStyle = '#32473c'
    captions[index].forEach((line, i) => ctx.fillText(line, x + 6, photos + 117 + i * 52))
  }
  ctx.strokeStyle = '#e0e2d5'
  ctx.lineWidth = 3
  ctx.setLineDash([14, 13])
  ctx.beginPath()
  ctx.moveTo(72, canvas.height - 52)
  ctx.lineTo(1368, canvas.height - 52)
  ctx.stroke()
  ctx.fillStyle = '#ffdf81'
  ctx.beginPath()
  ctx.arc(720, top + 318, 51, 0, 2 * Math.PI)
  ctx.fill()
  ctx.translate(720, top + 316)
  ctx.rotate(-0.14)
  ctx.fillStyle = '#126440'
  ctx.beginPath()
  ctx.moveTo(0, 29)
  ctx.bezierCurveTo(-56, -9, -15, -38, 0, -15)
  ctx.bezierCurveTo(16, -38, 53, -10, 0, 29)
  ctx.fill()
  return asPng(canvas)
}
