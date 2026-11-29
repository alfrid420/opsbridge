// API client for the OpsBridge backend.
// Base URL comes from VITE_API_URL, defaulting to the local dev server.
export const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

function getToken() {
  return localStorage.getItem('opsbridge_token')
}

export async function api(path, { method = 'GET', body = null } = {}) {
  const headers = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`
  const res = await fetch(`${API_URL}${path}`, {
    method,
    headers,
    body: body ? JSON.stringify(body) : null,
  })
  const text = await res.text()
  let data = null
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    data = text
  }
  if (!res.ok) {
    const message = (data && data.detail) || `Request failed (${res.status})`
    throw new Error(typeof message === 'string' ? message : JSON.stringify(message))
  }
  return data
}

export async function login(email, password) {
  const data = await api('/api/auth/login', { method: 'POST', body: { email, password } })
  localStorage.setItem('opsbridge_token', data.access_token)
  localStorage.setItem('opsbridge_user', JSON.stringify(data.user))
  return data.user
}

export function logout() {
  localStorage.removeItem('opsbridge_token')
  localStorage.removeItem('opsbridge_user')
}

export function currentUser() {
  try {
    return JSON.parse(localStorage.getItem('opsbridge_user') || 'null')
  } catch {
    return null
  }
}
