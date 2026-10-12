const request = async (path, options = {}) => {
  const response = await fetch(path, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...options.headers },
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    const error = new Error(data.detail?.[0]?.msg || 'The request could not be completed.')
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
