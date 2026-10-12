const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '')

const request = async (path, options = {}) => {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...options.headers },
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    const detail = typeof data.detail === 'string' ? data.detail : data.detail?.[0]?.msg
    const error = new Error(detail || 'The request could not be completed.')
    error.status = response.status
    throw error
  }
  return data
}

export const getHealth = () => request('/api/health')
export const getSuggestions = () => request('/api/suggestions')
export const askQuestion = (query) => request('/api/ask', {
  method: 'POST',
  body: JSON.stringify({ query }),
})
export const sendFeedback = (query, source, vote) => request('/api/feedback', {
  method: 'POST',
  body: JSON.stringify({ query, source, vote }),
})
