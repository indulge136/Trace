import { localZone, zoneLabel } from '@/time'
import { api } from '@/api/client'
import type { FeedRecord, Page } from '@/types'
export const permissions = {
  private: '仅自己',
  selected: '指定好友',
  public: '所有人',
}
export const reactions: Record<string, string> = {
  seen: '看到了',
  like: '喜欢',
  laugh: '好有趣',
  pat: '拍一拍',
  sticker: '送朵花',
  together: '下次一起去',
}
export interface Draft {
  id: string
  version: number
  source_record_id: string | null
  base_version: number | null
  updated_at: string
  payload: Partial<FeedRecord> & { voice_pcm?: null }
  has_voice?: boolean
  media_ids: string[]
}
export function recordTime(item: FeedRecord) {
  const display = item.occurred_at.slice(0, 16).replace('T', ' ')
  return item.timezone && item.timezone !== localZone ? display + ' · ' + zoneLabel(item.timezone) : display
}
export function recordPreview(
  item: Partial<Pick<FeedRecord, 'body' | 'media_ids' | 'voice_ms'>>,
  fallback: string,
) {
  if (item.body) return item.body
  if (item.voice_ms) return '语音足迹 · ' + Math.ceil(item.voice_ms / 1000) + ' 秒'
  return item.media_ids?.length ? '查看照片' : fallback
}
export function localTime(value?: string) {
  const time = value ? new Date(value) : new Date()
  return new Date(time.getTime() - time.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}
export async function allPages<T>(path: string, signal?: AbortSignal) {
  let cursor: string | null = null
  const items: T[] = []
  do {
    const response: Page<T> = await api(
      path +
        (path.includes('?') ? '&' : '?') +
        'limit=100' +
        (cursor ? '&cursor=' + encodeURIComponent(cursor) : ''),
      { signal },
    )
    cursor = response.next_cursor
    items.push(...response.items)
  } while (cursor)
  return items
}
