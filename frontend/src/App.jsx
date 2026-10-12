import { useEffect, useState } from 'react'
import { askQuestion, getHealth, getSuggestions } from './api.js'
import AnswerCard from './components/AnswerCard.jsx'
import Disclaimer from './components/Disclaimer.jsx'
import HistorySidebar from './components/HistorySidebar.jsx'
import SearchBox from './components/SearchBox.jsx'

const DEFAULT_DISCLAIMER = 'General information, not legal advice. Consult a qualified advocate for your case.'

export default function App() {
  const [apiStatus, setApiStatus] = useState('Checking API…')
  const [query, setQuery] = useState('')
  const [suggestions, setSuggestions] = useState([])
  const [result, setResult] = useState(null)
  const [submittedQuery, setSubmittedQuery] = useState('')
  const [history, setHistory] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [historyOpen, setHistoryOpen] = useState(false)

  useEffect(() => {
    getHealth()
      .then((data) => setApiStatus(data.status === 'ok' ? 'API connected' : 'API unavailable'))
      .catch(() => setApiStatus('API unavailable'))
    getSuggestions().then(setSuggestions).catch(() => setSuggestions([]))
  }, [])

  async function submitQuestion(value = query) {
    const cleanQuery = value.trim()
    if (cleanQuery.length < 3 || cleanQuery.length > 300 || loading) return
    setQuery(cleanQuery)
    setSubmittedQuery(cleanQuery)
    setLoading(true)
    setError('')
    setResult(null)
    try {
      const answer = await askQuestion(cleanQuery)
      setResult(answer)
      setHistory((items) => [
        {
          id: `${Date.now()}-${cleanQuery}`,
          query: cleanQuery,
          title: answer.title,
          time: new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }),
        },
        ...items.filter((item) => item.query.toLocaleLowerCase() !== cleanQuery.toLocaleLowerCase()),
      ].slice(0, 20))
    } catch (requestError) {
      setError(requestError.status === 422
        ? requestError.message
        : 'We couldn’t connect to the guidance service. Check your connection and try again.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="app-shell">
      <HistorySidebar
        items={history}
        isOpen={historyOpen}
        onSelect={submitQuestion}
        onClose={() => setHistoryOpen(false)}
      />

      <main className="main-content">
        <header className="site-header">
          <button className="menu-button" type="button" onClick={() => setHistoryOpen(true)} aria-label="Open search history">☰</button>
          <a className="brand" href="/" aria-label="Legal Lens home"><span className="brand-mark">LL</span><span>Legal Lens</span></a>
          <div className="connection" role="status"><span className={`status-dot ${apiStatus === 'API connected' ? 'online' : ''}`} />{apiStatus}</div>
        </header>

        <section className="hero" aria-labelledby="page-title">
          <p className="eyebrow">Legal guidance for India</p>
          <h1 id="page-title">Understand your next step.</h1>
          <p className="intro">Ask a question about an Indian legal process. Get clear steps, useful documents and the right authority to contact.</p>
        </section>

        <SearchBox
          query={query}
          onChange={setQuery}
          onSubmit={submitQuestion}
          suggestions={suggestions}
          loading={loading}
        />

        {loading && <p className="loading" role="status"><span className="spinner" /> Looking for relevant guidance…</p>}
        {error && <div className="error-box" role="alert"><p>{error}</p><button className="secondary-button" type="button" onClick={() => submitQuestion(submittedQuery)}>Retry</button></div>}
        {result && <AnswerCard query={submittedQuery} result={result} onAsk={submitQuestion} loading={loading} />}
        {!loading && !error && !result && <p className="empty-state">Choose a suggested question or type your own to get started.</p>}
      </main>

      <Disclaimer text={result?.disclaimer || DEFAULT_DISCLAIMER} />
    </div>
  )
}
