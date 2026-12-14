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

export function borrowBook(id, quantity) {
  return http.post(`/books/${id}/borrow`, { quantity })
}

export function returnBook(id, quantity) {
  return http.post(`/books/${id}/return`, { quantity })
}
