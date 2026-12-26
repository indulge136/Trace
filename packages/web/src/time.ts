export const localZone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Shanghai'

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
