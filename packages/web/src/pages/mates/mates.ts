import { instant, localInput, localZone, shiftDay, zoneLabel } from '@/time'
export { instant, localInput, localZone } from '@/time'
import type { FeedRecord, Place, Topic, User } from '@/types'

export type Mode = 'online' | 'offline' | 'either'
export const mealTypes = ['不限餐次', '早餐', '午餐', '下午茶', '晚餐', '夜宵'] as const
export type MealType = (typeof mealTypes)[number]
export const mealHours = {
  早餐: ['08:00', '09:00'],
  午餐: ['12:00', '13:00'],
  下午茶: ['15:00', '16:30'],
  晚餐: ['18:00', '19:30'],
  夜宵: ['21:00', '22:30'],
}
export const mealStyles = [
  '只约这一顿',
  '长期饭搭子',
  '随和不强求聊天',
  '刚来到这座城市',
  '慢热',
  '想认识新朋友',
  '我来带路',
  '各付各的',
]
export function readMeal(value: unknown) {
  return mealTypes.find((item) => item === value) || '不限餐次'
}
export const modeLabel = { online: '线上', offline: '线下', either: '线上线下均可', all: '全部' }
export const stateLabel = { open: '招募中', paused: '已暂停', closed: '已结束', expired: '已到期' }
export const weekNames = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']

export interface Span {
  start_at: string
  end_at: string
}
export interface Once extends Span {
  kind: 'once'
  timezone: string
}
export interface Weekly {
  kind: 'weekly'
  timezone: string
  iso_weekday: number
  start_minute: number
  duration_min: number
  valid_from?: string
  valid_until?: string
  fold?: 0 | 1
}
export type Availability = Once | Weekly
export interface ParsedIntent {
  meal_type: MealType | null
  preferences: Topic[]
  mode: Mode | null
  node: Place | null
  windows: Availability[]
  topics: Topic[]
  notices: string[]
}
export interface MateTemplate {
  id: string
  name: string
  body: string
  mode: Mode
  topics: Topic[]
  preferences: Topic[]
}
export interface MatePost {
  meal_type: MealType | null
  id: string
  author: User
  title: string | null
  body: string
  mode: Mode
  node: Place | null
  source_record_id: string | null
  source_record: FeedRecord | null
  topics: Topic[]
  preferences: Topic[]
  windows: Availability[]
  people_min: number | null
  people_max: number | null
  expires_at: string | null
  status: keyof typeof stateLabel
  state: 'open' | 'paused' | 'closed'
  responder_count: number
  my_root_id: string | null
  version: number
  created_at: string
  updated_at: string
  can_manage: boolean
  can_reply: boolean
  match_reasons?: string[]
  next_overlap?: Span
  distance_m?: number | null
}
export interface Reply {
  id: string
  root_id: string | null
  author: User
  topic_id: string | null
  topic_label: string | null
  body: string
  version: number
  created_at: string
  replies: Reply[]
}
export interface ListPage<T> {
  items: T[]
  next_cursor: string | null
}

export function topicInput(items: Topic[]) {
  return items.map((item) => (item.id ? { id: item.id } : { name: item.name.trim() }))
}

export function peopleText(post: MatePost): string {
  const { people_min: low, people_max: high } = post
  if (low && high) return low === high ? low + ' 人' : low + '–' + high + ' 人'
  if (low) return '至少 ' + low + ' 人'
  return high ? '至多 ' + high + ' 人' : ''
}

export function shortDate(value: string) {
  return new Date(value).toLocaleString('zh-CN', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  })
}

export function timeLabel(minutes: number): string {
  return String(Math.floor(minutes / 60) % 24).padStart(2, '0') + ':' + String(minutes % 60).padStart(2, '0')
}

export function wholeDay(windows: Availability[]) {
  const item = windows[0]
  if (windows.length !== 1 || item.kind !== 'once') return
  const start = localInput(item.start_at, item.timezone)
  const day = start.slice(0, 10)
  if (start.endsWith('T00:00') && localInput(item.end_at, item.timezone) === shiftDay(day, 1) + 'T00:00')
    return day
}

// A day used as a search filter isn't a promise to be available for 24 hours.
export function proposedWindows(windows: Availability[], meal: MealType): Availability[] {
  const date = wholeDay(windows)
  if (!date) return windows
  if (meal === '不限餐次') return []
  const timezone = windows[0].timezone
  const [from, until] = mealHours[meal]
  try {
    const start_at = instant(date + 'T' + from, timezone)
    if (Date.parse(start_at) <= Date.now()) return []
    return [{ kind: 'once', start_at, end_at: instant(date + 'T' + until, timezone), timezone }]
  } catch {
    return []
  }
}

export function spanLabel(span: Span, timezone = localZone) {
  const start = localInput(span.start_at, timezone)
  const end = localInput(span.end_at, timezone)
  const from = start.slice(5).replace('-', '/').replace('T', ' ')
  const until =
    start.slice(0, 10) === end.slice(0, 10) ? end.slice(11) : end.slice(5).replace('-', '/').replace('T', ' ')
  return from + '–' + until + (timezone === localZone ? '' : ' · ' + zoneLabel(timezone))
}

export function windowLabel(window: Availability, repeated?: string): string {
  const zone = window.timezone === localZone ? '' : ' · ' + zoneLabel(window.timezone)
  if (window.kind === 'once') {
    const date = wholeDay([window])
    if (date) return date.replaceAll('-', '/') + ' 全天' + zone
    const from = localInput(window.start_at, window.timezone)
    const until = localInput(window.end_at, window.timezone)
    const same = until.slice(0, 10) === from.slice(0, 10)
    return from.replace('T', ' ') + '–' + (same ? until.slice(11) : until.replace('T', ' ')) + zone
  }
  const start = window.start_minute
  const end = start + window.duration_min
  const dates =
    (window.valid_from ? ' 从 ' + window.valid_from : '') +
    (window.valid_until ? ' 至 ' + window.valid_until : '')
  return (
    (repeated || '每' + weekNames[window.iso_weekday - 1]) +
    ' ' +
    timeLabel(start) +
    '–' +
    (end >= 1440 ? '次日' : '') +
    timeLabel(end) +
    dates +
    zone
  )
}

export function readWindowsParam(value: unknown): Availability[] {
  if (!value) return []
  try {
    const data = JSON.parse(String(value))
    if (!Array.isArray(data) || data.length > 100) throw new Error()
    return data.map((item) => {
      if (typeof item?.timezone !== 'string') throw new Error()
      new Intl.DateTimeFormat('zh-CN', { timeZone: item.timezone })
      if (item.kind === 'once') {
        if (!(Date.parse(item.end_at) > Date.parse(item.start_at))) throw new Error()
        return { kind: 'once', timezone: item.timezone, start_at: item.start_at, end_at: item.end_at }
      }
      if (
        item.kind !== 'weekly' ||
        !Number.isInteger(item.iso_weekday) ||
        item.iso_weekday < 1 ||
        item.iso_weekday > 7 ||
        !Number.isInteger(item.start_minute) ||
        item.start_minute < 0 ||
        item.start_minute >= 1440 ||
        !Number.isInteger(item.duration_min) ||
        item.duration_min < 1 ||
        item.duration_min > 1440
      )
        throw new Error()
      return {
        kind: 'weekly',
        timezone: item.timezone,
        iso_weekday: item.iso_weekday,
        start_minute: item.start_minute,
        duration_min: item.duration_min,
        fold: item.fold,
        valid_from: item.valid_from,
        valid_until: item.valid_until,
      }
    })
  } catch {
    throw new Error('链接中的时间条件无效，请清空后重新选择')
  }
}

export function queryRanges(values: Availability[]): Span[] {
  const spans: Span[] = []
  for (const item of values) {
    if (item.kind === 'once') {
      spans.push({ start_at: item.start_at, end_at: item.end_at })
      continue
    }
    const today = localInput(new Date(), item.timezone).slice(0, 10)
    const base = Date.parse(today + 'T00:00:00Z')
    // Include yesterday if the chosen time is still running after midnight.
    for (let i = -1; i < 28; i++) {
      const day = new Date(base + i * 86400000)
      if ((day.getUTCDay() || 7) !== item.iso_weekday) continue
      const start = instant(
        day.toISOString().slice(0, 10) + 'T' + timeLabel(item.start_minute),
        item.timezone,
        item.fold,
      )
      const end = new Date(Date.parse(start) + item.duration_min * 60000)
      if (i >= 0 || end.getTime() > Date.now()) spans.push({ start_at: start, end_at: end.toISOString() })
    }
  }
  return spans
}
