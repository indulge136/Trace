import { parse } from 'exifr'
import { requestKey } from '@/api/client'
import { localInput } from '@/time'
import type { Place } from '@/types'
import { clock, type Position } from './capture'

export interface Snapshot {
  id: string
  file: File
  url: string
  at: string
  fallback: boolean
  point: Position | null
  mediaId?: string
}
export interface PhotoGroup {
  id: string
  at: string
  photos: Snapshot[]
  point: Position | null
  place: Place | null
  name: string
  selected: boolean
  body: string
  expanded: boolean
  signature?: string
  key?: string
}
export async function readPhoto(file: File): Promise<Snapshot> {
  const meta = await parse(file, { reviveValues: false }).catch(() => null)
  const lat = meta?.latitude,
    lon = meta?.longitude
  const point =
    Number.isFinite(lat) && Number.isFinite(lon) && Math.abs(lat) <= 90 && Math.abs(lon) <= 180
      ? { lat, lon }
      : null
  const value = meta?.DateTimeOriginal || meta?.CreateDate
  const offset = meta?.OffsetTimeOriginal || meta?.OffsetTimeDigitized || ''
  const iso = String(value).replace(/^(\d{4}):(\d{2}):(\d{2}) /, '$1-$2-$3T')
  const time = Date.parse(iso + (/^[+-]\d{2}:\d{2}$/.test(offset) ? offset : ''))
  const fallback = !Number.isFinite(time)
  const at = localInput(new Date(fallback ? file.lastModified || Date.now() : time))
  return { id: requestKey(), file, url: URL.createObjectURL(file), at, fallback, point }
}
export function groupFrom(photo: Snapshot): PhotoGroup {
  return {
    id: requestKey(),
    at: photo.at,
    photos: [photo],
    point: photo.point,
    place: null,
    name: clock(Date.parse(photo.at)) + ' 的照片',
    selected: true,
    body: '',
    expanded: false,
  }
}

// Re-encoding in the browser strips camera metadata, including the original GPS tags.
export async function imageCopy(photo: Snapshot): Promise<File> {
  const source = new Image()
  source.src = photo.url
  try {
    await source.decode()
  } catch {
    throw new Error('无法读取这张照片，请尝试 JPEG、PNG 或 WebP 格式。')
  }
  const canvas = document.createElement('canvas')
  const scale = Math.min(1, 2400 / Math.max(source.naturalWidth, source.naturalHeight))
  canvas.width = Math.max(1, Math.round(source.naturalWidth * scale))
  canvas.height = Math.max(1, Math.round(source.naturalHeight * scale))
  const context = canvas.getContext('2d')
  if (!context) throw new Error('无法处理照片，请尝试其他浏览器。')
  context.fillStyle = '#fff'
  context.fillRect(0, 0, canvas.width, canvas.height)
  context.drawImage(source, 0, 0, canvas.width, canvas.height)
  const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, 'image/jpeg', 0.92))
  canvas.width = canvas.height = 0
  if (!blob) throw new Error('处理照片失败，请重试。')
  return new File([blob], 'Trace.jpg', { type: 'image/jpeg' })
}
