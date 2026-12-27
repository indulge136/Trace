import { mediaUrl } from '@/api/client'

export const themes = [
  { name: '青草', paper: '#e2f4d9', ink: '#123f2e', accent: '#147c46', tape: '#ffdc71' },
  { name: '落日', paper: '#fff0cc', ink: '#582c21', accent: '#ad4728', tape: '#ffab86' },
  { name: '夜航', paper: '#172e49', ink: '#f6f9ff', accent: '#9de1ff', tape: '#5893cc' },
]
export interface Poster {
  title: string
  period: string
  stats: [number, string][]
  photos: string[]
  theme: number
}

export async function decodePhoto(id: string) {
  const image = new Image()
  image.src = mediaUrl(id)
  await image.decode()
  return image
}

export function crop(
  ctx: CanvasRenderingContext2D,
  image: HTMLImageElement,
  x: number,
  y: number,
  width: number,
  height: number,
) {
  const scale = Math.max(width / image.naturalWidth, height / image.naturalHeight)
  const w = width / scale
  const h = height / scale
  ctx.drawImage(image, (image.naturalWidth - w) / 2, (image.naturalHeight - h) / 2, w, h, x, y, width, height)
}

// Render the same local image for preview and export. Only selected photos are decoded.
export async function drawPoster(data: Poster) {
  const images = await Promise.all(data.photos.map(decodePhoto))
  const canvas = document.createElement('canvas')
  canvas.width = 1080
  canvas.height = images.length ? 1350 : 525
  const ctx = canvas.getContext('2d')!
  const palette = themes[data.theme]
  const font = 'Nunito, "PingFang SC", "Microsoft YaHei", sans-serif'
  ctx.fillStyle = palette.paper
  ctx.fillRect(0, 0, canvas.width, canvas.height)
  ctx.fillStyle = palette.accent
  ctx.font = '1000 55px ' + font
  ctx.fillText('Trace', 68, 100)
  ctx.font = '700 33px ' + font
  ctx.textAlign = 'right'
  ctx.fillText(data.period, 1012, 93)
  ctx.textAlign = 'left'
  ctx.font = '900 78px ' + font
  const width = Math.min(938, ctx.measureText(data.title).width)
  ctx.lineCap = 'round'
  ctx.lineWidth = 30
  ctx.strokeStyle = palette.tape
  ctx.beginPath()
  ctx.moveTo(78, 235)
  ctx.lineTo(width + 62, 220)
  ctx.stroke()
  ctx.fillStyle = palette.ink
  ctx.fillText(data.title, 64, 229, 936)
  if (images.length) {
    ctx.save()
    ctx.translate(540, 680)
    ctx.rotate(-0.026)
    ctx.fillStyle = '#fff'
    ctx.fillRect(-480, -379, 960, 758)
    const rest = images.length - 1
    const bottom = rest > 1 ? 248 : 0
    const single = rest === 1
    crop(ctx, images[0], -460, -359, single ? 454 : 920, 718 - bottom)
    if (single) crop(ctx, images[1], 6, -359, 454, 718)
    if (bottom) {
      const w = (920 - (rest - 1) * 12) / rest
      for (let i = 0; i < rest; i++) crop(ctx, images[i + 1], -460 + i * (w + 12), 123, w, 236)
    }
    ctx.rotate(0.09)
    ctx.fillStyle = palette.tape
    ctx.fillRect(-152, -406, 304, 63)
    ctx.restore()
  }
  ctx.textAlign = 'center'
  for (const [i, [value, label]] of data.stats.entries()) {
    const x = 202 + i * 338
    ctx.fillStyle = palette.ink
    ctx.font = '1000 91px ' + font
    ctx.fillText(String(value), x, canvas.height - 134, 285)
    ctx.fillStyle = palette.accent
    ctx.font = '700 34px ' + font
    ctx.fillText(label, x, canvas.height - 69)
  }
  return asPng(canvas)
}

export function asPng(canvas: HTMLCanvasElement) {
  return new Promise<Blob>((resolve, reject) =>
    canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error('生成图片失败'))), 'image/png'),
  )
}
