import { FLOW_RANGE_MAX_DAYS, flowSpanDays } from './datetime.mjs'

export const TEXT_MAX = 50
export const OPERATOR_MAX = 50
export const REMARK_MAX = 200
export const LOCATION_MAX = 32
export const SEGMENT_MAX = 999999

const LOCATION_RE = /^F\d+-Z\d+-S\d+-L\d+-\d+-\d+$/

export const LOCATION_HINT = '位置格式应为 F{楼层}-Z{区}-S{排}-L{层}-{格}-{复本编号}'

export function charLength(value) {
  return Array.from(String(value ?? '')).length
}

export function normalizeIsbn(value) {
  return String(value || '').replace(/[\s-]/g, '').toUpperCase()
}

export function isValidIsbn10(isbn) {
  if (!/^\d{9}[\dX]$/.test(isbn)) return false
  let sum = 0
  for (let index = 0; index < 10; index += 1) {
    const char = isbn.charAt(index)
    sum += (char === 'X' ? 10 : Number(char)) * (10 - index)
  }
  return sum % 11 === 0
}

export function isValidIsbn13(isbn) {
  if (!/^\d{13}$/.test(isbn)) return false
  let sum = 0
  for (let index = 0; index < 13; index += 1) {
    sum += Number(isbn.charAt(index)) * (index % 2 === 0 ? 1 : 3)
  }
  return sum % 10 === 0
}

export function isValidIsbn(isbn) {
  return isValidIsbn10(isbn) || isValidIsbn13(isbn)
}

export function isValidDate(value) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false
  const [year, month, day] = value.split('-').map(Number)
  const date = new Date(Date.UTC(year, month - 1, day))
  return date.getUTCFullYear() === year
    && date.getUTCMonth() === month - 1
    && date.getUTCDate() === day
}

function validateText(field, value, label) {
  const text = String(value ?? '').trim()
  if (!text) return `请输入${label}`
  if (charLength(text) > TEXT_MAX) return `${label}长度需为 1-50`
  return ''
}

export function validateBookField(field, form, context = {}) {
  const { isEdit = false, existingIsbns = [] } = context
  if (field === 'title') return validateText('title', form.title, '书名')
  if (field === 'author') return validateText('author', form.author, '作者')
  if (field === 'publisher') return validateText('publisher', form.publisher, '出版社')
  if (field === 'isbn') {
    if (isEdit) return ''
    const isbn = normalizeIsbn(form.isbn)
    if (!isbn) return '请输入 ISBN'
    if (!isValidIsbn(isbn)) return 'ISBN 格式不正确'
    if (existingIsbns.some((item) => normalizeIsbn(item) === isbn)) return 'ISBN 已存在'
    return ''
  }
  if (field === 'publishDate') {
    const value = form.publishDate
    if (value && !isValidDate(value)) return '出版时间格式应为 YYYY-MM-DD'
    return ''
  }
  if (field === 'status') {
    if (form.status !== 'normal' && form.status !== 'disabled') return '请选择状态'
    return ''
  }
  return ''
}

export function normalizeLocation(value) {
  return String(value ?? '').trim().toUpperCase()
}

export function validateLocation(value, copyNo) {
  const location = normalizeLocation(value)
  if (!location) return '请输入位置'
  if (charLength(location) > LOCATION_MAX) return `位置长度不能超过 ${LOCATION_MAX}`
  if (!LOCATION_RE.test(location)) return LOCATION_HINT
  const parts = location.split('-')
  const segments = [
    Number(parts[0].slice(1)),
    Number(parts[1].slice(1)),
    Number(parts[2].slice(1)),
    Number(parts[3].slice(1)),
    Number(parts[4]),
    Number(parts[5]),
  ]
  if (segments.some((number) => !Number.isInteger(number) || number < 1 || number > SEGMENT_MAX)) {
    return '位置各数值段必须为正整数'
  }
  if (copyNo !== undefined && copyNo !== null && segments[5] !== Number(copyNo)) {
    return `位置末段必须等于复本编号 ${copyNo}`
  }
  return ''
}

export function validateOperator(value, label, required = true) {
  const text = String(value ?? '').trim()
  if (!text) return required ? `请输入${label}` : ''
  if (charLength(text) > OPERATOR_MAX) return `${label}长度需为 1-50`
  return ''
}

export function validateRemark(value) {
  const text = String(value ?? '').trim()
  if (charLength(text) > REMARK_MAX) return `备注长度不能超过 ${REMARK_MAX}`
  return ''
}

export function validateCopyIds(copyIds, verb = '操作') {
  const ids = Array.isArray(copyIds) ? copyIds : []
  if (ids.length === 0) return '请选择至少一个复本'
  if (ids.length > 100) return `单次最多${verb} 100 个复本`
  return ''
}

export function validateFlowRange(from, to) {
  if (!from || !to) return '请选择完整的操作时间起止日期'
  if (!isValidDate(from) || !isValidDate(to)) return '操作时间格式应为 YYYY-MM-DD'
  if (from > to) return '起始日期不能晚于结束日期'
  if (flowSpanDays(from, to) > FLOW_RANGE_MAX_DAYS) {
    return `时间跨度不能超过 ${FLOW_RANGE_MAX_DAYS} 个自然日`
  }
  return ''
}
