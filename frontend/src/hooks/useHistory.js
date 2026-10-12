import { useCallback, useEffect, useState } from 'react'

const STORAGE_KEY = 'legal-lens.search-history.v1'
const MAX_HISTORY_ITEMS = 30

function readHistory() {
  try {
    if (typeof window === 'undefined') return []
    const stored = JSON.parse(window.localStorage.getItem(STORAGE_KEY) || '[]')
    if (!Array.isArray(stored)) return []
    return stored.filter((item) => (
      item && typeof item.id === 'string' && typeof item.query === 'string'
      && typeof item.title === 'string' && typeof item.timestamp === 'string'
    )).slice(0, MAX_HISTORY_ITEMS)
  } catch {
    return []
  }
}

function sameLocalDay(left, right) {
  return left.getFullYear() === right.getFullYear()
    && left.getMonth() === right.getMonth()
    && left.getDate() === right.getDate()
}

export function groupHistoryItems(items, now = new Date()) {
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const yesterday = new Date(today)
  yesterday.setDate(yesterday.getDate() - 1)
  const groups = { Today: [], Yesterday: [], Earlier: [] }

  items.forEach((item) => {
    const timestamp = new Date(item.timestamp)
    if (Number.isNaN(timestamp.getTime())) groups.Earlier.push(item)
    else if (sameLocalDay(timestamp, today)) groups.Today.push(item)
    else if (sameLocalDay(timestamp, yesterday)) groups.Yesterday.push(item)
    else groups.Earlier.push(item)
  })
  return Object.entries(groups).filter(([, groupItems]) => groupItems.length > 0)
}

export default function useHistory() {
  const [history, setHistory] = useState(readHistory)

  useEffect(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(history.slice(0, MAX_HISTORY_ITEMS)))
    } catch {
      // Keep history usable for this visit if browser storage is disabled or full.
    }
  }, [history])

  const addHistory = useCallback((query, title = query) => {
    const cleanQuery = query.trim()
    if (!cleanQuery) return
    const item = {
      id: typeof crypto !== 'undefined' && crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`,
      query: cleanQuery,
      title: title || cleanQuery,
      timestamp: new Date().toISOString(),
    }
    setHistory((items) => [
      item,
      ...items.filter((existing) => existing.query.trim().toLocaleLowerCase() !== cleanQuery.toLocaleLowerCase()),
    ].slice(0, MAX_HISTORY_ITEMS))
  }, [])

  const deleteHistory = useCallback((id) => {
    setHistory((items) => items.filter((item) => item.id !== id))
  }, [])

  const clearHistory = useCallback(() => setHistory([]), [])

  return { history, addHistory, deleteHistory, clearHistory }
}
