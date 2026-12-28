export function duration(seconds: number): string {
  const minutes = Math.round(seconds / 60)
  const hours = Math.floor(minutes / 60)
  return hours ? `${hours} h ${minutes % 60} min` : `${minutes} min`
}

/** For example "Tue 2:05 PM CST", in the timezone of the place itself. */
export function localTime(epoch: number, timeZone: string): string {
  return new Intl.DateTimeFormat('en-US', {
    weekday: 'short',
    hour: 'numeric',
    minute: '2-digit',
    timeZone,
    timeZoneName: 'short',
  })
    .format(epoch * 1000)
    .replace(',', '')
}

export function miles(value: number): string {
  return `${value < 10 ? value.toFixed(1) : Math.round(value).toLocaleString('en-US')} mi`
}

/** The value a datetime-local input needs, some hours from now, on the hour. */
export function hoursFromNow(hours: number, now = new Date()): string {
  const time = new Date(now.getTime() + hours * 3_600_000)
  time.setMinutes(0, 0, 0)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${time.getFullYear()}-${pad(time.getMonth() + 1)}-${pad(time.getDate())}T${pad(time.getHours())}:00`
}
