import { instant, localInput, shiftDay } from '@/time'

export const zoneNames: Record<string, string> = {
  'Asia/Shanghai': '北京时间',
  'Asia/Tokyo': '东京时间',
  'Asia/Seoul': '首尔时间',
  'Asia/Bangkok': '曼谷时间',
  'Asia/Singapore': '新加坡时间',
  'Australia/Sydney': '悉尼时间',
  'Europe/London': '伦敦时间',
  'Europe/Paris': '巴黎时间',
  'America/New_York': '纽约时间',
  'America/Los_Angeles': '洛杉矶时间',
  UTC: '协调世界时',
}

export function zoneLabel(zone: string) {
  return Object.hasOwn(zoneNames, zone) ? zoneNames[zone] : zone
}

export function quickSlots(zone: string, now: Date) {
  const local = localInput(now, zone)
  const today = local.slice(0, 10)
  const times = [
    { time: '08:00', label: '早上' },
    { time: '11:30', label: '中午' },
    { time: '18:00', label: '晚上' },
  ]
  return times
    .map(({ time, label }) => {
      const upcoming = time > local.slice(11)
      const day = upcoming ? today : shiftDay(today, 1)
      return { start: day + 'T' + time, label: (upcoming ? '今天' : '明天') + label }
    })
    .sort((a, b) => a.start.localeCompare(b.start))
}

export function quickTiming(zone = 'Asia/Shanghai', minutes = 60, start = '') {
  const at = start ? Date.parse(instant(start, zone)) : Date.now()
  const wallTime = (offset: number) => localInput(new Date(at + offset * 60000), zone)
  return {
    zone,
    minutes,
    mode: start ? 'slot' : 'now',
    start: wallTime(0),
    end: wallTime(minutes),
    due: wallTime(minutes + 30),
  }
}
export type Timing = ReturnType<typeof quickTiming> & { planned: string }

export function visitTimes({ start, end, due, zone, planned }: Timing) {
  try {
    new Intl.DateTimeFormat('zh-CN', { timeZone: zone })
  } catch {
    throw new Error('请检查目的地时区，例如 Asia/Shanghai')
  }
  const starts_at = instant(start, zone)
  const ends_at = instant(end, zone)
  const due_at = instant(due, zone)
  const planned_visit_at = planned ? instant(planned, zone) : null
  const duration = (Date.parse(ends_at) - Date.parse(starts_at)) / 60000
  const buffer = (Date.parse(due_at) - Date.parse(ends_at)) / 60000
  if (duration < 30 || duration > 240) throw new Error('请留出 30 分钟到 4 小时的现场观察时间')
  if (buffer < 15 || buffer > 60) throw new Error('观察结束后，请留出 15 到 60 分钟整理报告')
  if (Date.parse(ends_at) - Date.now() <= 15 * 60000) throw new Error('已过接单截止时间，请重新选择观察时段')
  if (planned_visit_at && planned_visit_at < due_at)
    throw new Error('计划到访早于报告提交截止时间，请调整时段或到访时间')
  return { timezone: zone, starts_at, ends_at, due_at, planned_visit_at }
}
