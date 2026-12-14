export const TEXT_MAX = 50
export const TOTAL_MAX = 999999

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

export function isNonNegativeInteger(raw) {
  return /^\d+$/.test(String(raw))
}

function validateText(field, value, label) {
  const text = String(value ?? '').trim()
  if (!text) return `请输入${label}`
  if (charLength(text) > TEXT_MAX) return `${label}长度需为 1-50`
  return ''
}

export function validateBookField(field, form, context = {}) {
  const { isEdit = false, lent = 0, existingIsbns = [] } = context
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
  if (field === 'total') {
    const raw = form.total
    const total = Number(raw)
    if (!isNonNegativeInteger(raw) || !Number.isInteger(total) || total < 1 || total > TOTAL_MAX) {
      return '总数必须为不小于 1 的整数'
    }
    if (isEdit && total < lent) return `总数不能小于已借出数（${lent}）`
    return ''
  }
  if (field === 'available') {
    const raw = form.available
    const available = Number(raw)
    const total = Number(form.total)
    const totalValid = isNonNegativeInteger(form.total) && Number.isInteger(total) && total >= 1
    if (!isNonNegativeInteger(raw) || !Number.isInteger(available) || available < 0) {
      return '在库数必须为 0 到总数之间的整数'
    }
    if (totalValid && available > total) {
      return '在库数必须为 0 到总数之间的整数'
    }
    return ''
  }
  return ''
}

export function validateQuantity(mode, raw, book) {
  const quantity = Number(raw)
  const label = mode === 'borrow' ? '借出数量' : '还回数量'
  if (!/^\d+$/.test(String(raw)) || !Number.isInteger(quantity) || quantity < 1) {
    return `${label}必须为不小于 1 的整数`
  }
  const limit = mode === 'borrow' ? book.available : book.total - book.available
  if (quantity > limit) {
    return mode === 'borrow'
      ? `借出数量不能超过在库数（${limit}）`
      : `还回数量不能超过已借出数（${limit}）`
  }
  return ''
}
