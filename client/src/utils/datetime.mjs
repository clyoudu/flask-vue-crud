export const FLOW_RANGE_MAX_DAYS = 92

function pad2(value) {
  return String(value).padStart(2, '0')
}

export function formatDate(date) {
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`
}

export function defaultFlowRange(now = new Date()) {
  const end = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const start = new Date(end)
  start.setDate(start.getDate() - (FLOW_RANGE_MAX_DAYS - 1))
  return { from: formatDate(start), to: formatDate(end) }
}

export function flowSpanDays(from, to) {
  const start = new Date(`${from}T00:00:00`)
  const end = new Date(`${to}T00:00:00`)
  return Math.round((end - start) / 86400000) + 1
}

export function formatDateTime(value) {
  return String(value ?? '').replace('T', ' ')
}
