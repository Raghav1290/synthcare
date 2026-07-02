/* global URLSearchParams */
const BASE = '/api'

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...options.headers },
    ...options,
  })
  const data = await res.json()
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`)
  return data
}

export const api = {
  listPatients: (params = {}) => {
    const qs = new URLSearchParams(params).toString()
    return request(`/patients${qs ? '?' + qs : ''}`)
  },
  getPatient: (id) => request(`/patients/${id}`),
  getSummary: (id) => request(`/patients/${id}/summary`),
  query: (question) =>
    request('/query', { method: 'POST', body: JSON.stringify({ question }) }),
}
