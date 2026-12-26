// RFC 5545 text fields must stay on one logical line, even for user-entered addresses.
export function calendarText(value: string) {
  return value.replace(/([\\;,])/g, '\\$1').replace(/\r\n?|\n/g, '\\n')
}

export function calendarUTC(when: Date) {
  return when.toISOString().replace(/[-:]|[.][0-9]+/g, '')
}

// Fold at UTF-8 character boundaries. A continuation starts with one space.
function foldLine(line: string) {
  const encoder = new TextEncoder()
  let count = 0
  let result = ''
  for (const char of line) {
    const length = encoder.encode(char).length
    if (count + length > 75) {
      result += '\r\n '
      count = 1
    }
    result += char
    count += length
  }
  return result
}

export function downloadCalendar(name: string, entries: string[]) {
  const lines = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//Trace//' + name + '//ZH',
    ...entries,
    'END:VCALENDAR',
    '',
  ]
  const data = new Blob([lines.map(foldLine).join('\r\n')], { type: 'text/calendar;charset=utf-8' })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(data)
  link.download = 'Trace-' + name.toLowerCase() + '.ics'
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(link.href), 5000)
}
