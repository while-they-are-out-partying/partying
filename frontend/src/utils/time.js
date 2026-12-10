/**
 * Utilities for parsing backend UTC timestamps, formatting them in the user's
 * browser-local timezone, and formatting countdown durations as HH:MM:SS.
 */

export function parseUtcDate(value) {
  if (!value) return null
  if (value instanceof Date) {
    return Number.isNaN(value.getTime()) ? null : value
  }
  let str = String(value).trim()
  if (!str) return null
  if (/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}/.test(str)) {
    str = str.replace(' ', 'T')
  }
  if (!/(Z|[+-]\d{2}:?\d{2})$/i.test(str)) {
    str += 'Z'
  }
  const date = new Date(str)
  return Number.isNaN(date.getTime()) ? null : date
}

function pad2(n) {
  return String(n).padStart(2, '0')
}

export function formatLocalDateTime(value) {
  const date = parseUtcDate(value)
  if (!date) return ''
  const y = date.getFullYear()
  const m = pad2(date.getMonth() + 1)
  const d = pad2(date.getDate())
  const hh = pad2(date.getHours())
  const mm = pad2(date.getMinutes())
  const ss = pad2(date.getSeconds())
  return `${y}-${m}-${d} ${hh}:${mm}:${ss}`
}

export function toLocalDatetimeInputValue(value = new Date()) {
  const date = value instanceof Date ? value : parseUtcDate(value)
  if (!date || Number.isNaN(date.getTime())) return ''
  return (
    `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}` +
    `T${pad2(date.getHours())}:${pad2(date.getMinutes())}`
  )
}

export function localDatetimeInputToUtcIso(localValue) {
  if (!localValue) return null
  const date = new Date(localValue)
  if (Number.isNaN(date.getTime())) return null
  return date.toISOString()
}

export function getLocalTimezoneLabel() {
  try {
    const parts = new Intl.DateTimeFormat(undefined, { timeZoneName: 'short' }).formatToParts(new Date())
    const tzPart = parts.find((p) => p.type === 'timeZoneName')
    return tzPart?.value || Intl.DateTimeFormat().resolvedOptions().timeZone || 'Local'
  } catch {
    return 'Local'
  }
}

export function formatDurationHms(totalSeconds) {
  const sec = Math.max(0, Math.floor(Number(totalSeconds) || 0))
  const hours = Math.floor(sec / 3600)
  const minutes = Math.floor((sec % 3600) / 60)
  const seconds = sec % 60
  return `${pad2(hours)} hrs : ${pad2(minutes)} min : ${pad2(seconds)} sec`
}
