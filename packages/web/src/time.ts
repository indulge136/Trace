export const localZone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Shanghai'

export const zoneNames: Record<string, string> = {
  'Asia/Shanghai': '北京时间',
  'Asia/Hong_Kong': '香港时间',
  'Asia/Taipei': '台北时间',
  'Asia/Tokyo': '东京时间',
  'Asia/Seoul': '首尔时间',
  'Asia/Bangkok': '曼谷时间',
  'Asia/Singapore': '新加坡时间',
  'Asia/Dubai': '迪拜时间',
  'Asia/Kuala_Lumpur': '吉隆坡时间',
  'Australia/Sydney': '悉尼时间',
  'Pacific/Auckland': '奥克兰时间',
  'Europe/Berlin': '柏林时间',
  'Europe/London': '伦敦时间',
  'Europe/Paris': '巴黎时间',
  'America/Toronto': '多伦多时间',
  'America/Vancouver': '温哥华时间',
  'America/Chicago': '芝加哥时间',
  'America/New_York': '纽约时间',
  'America/Los_Angeles': '洛杉矶时间',
  UTC: '协调世界时',
}

export function zoneLabel(zone: string = localZone) {
  return Object.hasOwn(zoneNames, zone) ? zoneNames[zone] : zone
}

export function isDay(value: unknown): value is string {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value) || value.startsWith('0000'))
    return false
  const date = new Date(value + 'T00:00:00Z')
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value
}

export const dayLength = 86400000
// ISO day keys are UTC dates, so DST transitions never change their spacing.
export function shiftDay(day: string, by: number) {
  return new Date(Date.parse(day) + by * dayLength).toISOString().slice(0, 10)
}

export function localInput(value: string | Date, timeZone = localZone): string {
  const parts = new Intl.DateTimeFormat('sv-SE', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(new Date(value))
  const get = (type: string) => parts.find((part) => part.type === type)?.value ?? ''
  return [get('year'), get('month'), get('day')].join('-') + 'T' + get('hour') + ':' + get('minute')
}

// Test both offsets around a potential clock transition before converting a wall time.
export function instant(local: string, zone: string, fold?: number): string {
  const naive = Date.parse(local + ':00Z')
  if (!Number.isFinite(naive)) throw new Error('请填写完整日期和时间')
  const possible = new Set<string>()
  for (const sample of [naive - 86400000, naive + 86400000]) {
    const offset = Date.parse(localInput(new Date(sample), zone) + ':00Z') - sample
    const date = new Date(naive - offset)
    if (localInput(date, zone) === local) possible.add(date.toISOString())
  }
  const ordered = [...possible].sort()
  if (!ordered.length) throw new Error('此时间因夏令时跳过，请调整时间')
  if (ordered.length > 1 && fold === undefined) throw new Error('此时间重复出现，请指定使用哪一次')
  return ordered[fold ?? 0] ?? ordered[0]
}
