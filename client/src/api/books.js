import axios from 'axios'

const baseURL = import.meta.env.VITE_API_BASE || 'http://localhost:5001'

const http = axios.create({ baseURL, timeout: 10000 })

export function extractError(error) {
  const data = error && error.response && error.response.data
  if (data && data.message) return data.message
  return '网络异常，请稍后重试'
}

function compactParams(filters) {
  const params = {}
  Object.keys(filters).forEach((key) => {
    const value = filters[key]
    if (value !== undefined && value !== null && String(value).trim() !== '') {
      params[key] = value
    }
  })
  return params
}

export function listBooks(filters = {}) {
  return http.get('/books', { params: compactParams(filters) })
}

export function getBook(id) {
  return http.get(`/books/${id}`)
}

export function createBook(payload) {
  return http.post('/books', payload)
}

export function updateBook(id, payload) {
  return http.put(`/books/${id}`, payload)
}

export function deleteBook(id) {
  return http.delete(`/books/${id}`)
}

export function batchDeleteBooks(ids) {
  return http.post('/books/batch-delete', { ids })
}

export function listCopies(bookId) {
  return http.get(`/books/${bookId}/copies`)
}

export function createCopy(bookId, payload) {
  return http.post(`/books/${bookId}/copies`, payload)
}

export function updateCopy(bookId, copyId, payload) {
  return http.put(`/books/${bookId}/copies/${copyId}`, payload)
}

export function deleteCopy(bookId, copyId) {
  return http.delete(`/books/${bookId}/copies/${copyId}`)
}

export function borrowCopies(bookId, payload) {
  return http.post(`/books/${bookId}/borrow`, payload)
}

export function returnCopies(bookId, payload) {
  return http.post(`/books/${bookId}/return`, payload)
}

export function disableCopy(bookId, copyId, payload) {
  return http.post(`/books/${bookId}/copies/${copyId}/disable`, payload)
}

export function enableCopy(bookId, copyId, payload) {
  return http.post(`/books/${bookId}/copies/${copyId}/enable`, payload)
}

export function listCopyFlows(bookId, copyId, page = 1) {
  return http.get(`/books/${bookId}/copies/${copyId}/flows`, { params: { page } })
}

export function listFlows(filters = {}) {
  return http.get('/flows', { params: compactParams(filters) })
}
