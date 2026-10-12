import { useEffect, useState } from 'react'
import { askQuestion, getHealth, getSuggestions, sendFeedback } from './api.js'

function AnswerCard({ query, result, onAsk }) {
  const [feedback, setFeedback] = useState('')
  const [feedbackBusy, setFeedbackBusy] = useState(false)
  const answer = result.answer
  const canVote = result.source === 'curated' || result.source === 'ai'

  async function vote(value) {
    setFeedbackBusy(true)
    try {
      await sendFeedback(query, result.source, value)
      setFeedback(value === 'up' ? 'Thanks for your feedback.' : 'Thanks. We’ll use this to improve the guidance.')
    } catch {
      setFeedback('Feedback could not be saved right now.')
    } finally {
      setFeedbackBusy(false)
    }
  }

  return (
    <article className="answer-card" aria-live="polite">
      <div className="answer-topline">
        <span className={`badge ${result.source === 'curated' ? 'badge-verified' : result.source === 'ai' ? 'badge-ai' : 'badge-fallback'}`}>
          {result.source === 'curated' ? 'Verified answer' : result.source === 'ai' ? result.ai_disclaimer : 'Suggestions'}
        </span>
        {Number.isFinite(result.confidence) && <span className="confidence">Match {Math.round(result.confidence * 100)}%</span>}
      </div>

      {result.title && <h2>{result.title}</h2>}
      {result.corrected_query && <p className="corrected">Showing results for: <strong>{result.corrected_query}</strong></p>}
      {result.message && <p className="answer-message">{result.message}</p>}

      {answer && (
        <>
          <p className="summary">{answer.summary}</p>
          {answer.steps?.length > 0 && <section><h3>What you can do</h3><ol>{answer.steps.map((step, index) => <li key={`${index}-${step}`}>{step}</li>)}</ol></section>}
          {answer.documents?.length > 0 && <section><h3>Useful documents</h3><ul>{answer.documents.map((item) => <li key={item}>{item}</li>)}</ul></section>}
          {answer.authority && <section><h3>Who to contact</h3><p>{answer.authority}</p></section>}
          {answer.warnings?.length > 0 && <section className="warning-box"><h3>Keep in mind</h3><ul>{answer.warnings.map((item) => <li key={item}>{item}</li>)}</ul></section>}
          {result.sources?.length > 0 && <section><h3>Sources</h3><ul>{result.sources.map((source) => <li key={source}>{/^https?:\/\//i.test(source) ? <a href={source.match(/https?:\/\/\S+/)?.[0]} target="_blank" rel="noreferrer">{source}</a> : source}</li>)}</ul></section>}
        </>
      )}

      {result.suggestions?.length > 0 && (
        <section className="suggestion-list"><h3>Try one of these</h3>{result.suggestions.map((suggestion) => (
          <button className="text-suggestion" key={suggestion} onClick={() => onAsk(suggestion)}>{suggestion}<span aria-hidden="true">→</span></button>
        ))}</section>
      )}

      {result.related_questions?.length > 0 && (
        <section className="related"><h3>Related questions</h3><div className="chip-list">{result.related_questions.map((question) => (
          <button className="chip" key={question} onClick={() => onAsk(question)}>{question}</button>
        ))}</div></section>
      )}

      {canVote && <div className="feedback-row"><span>Was this helpful?</span><button aria-label="Helpful" disabled={feedbackBusy} onClick={() => vote('up')}>👍</button><button aria-label="Not helpful" disabled={feedbackBusy} onClick={() => vote('down')}>👎</button>{feedback && <small role="status">{feedback}</small>}</div>}
    </article>
  )
}

export default function App() {
  const [apiStatus, setApiStatus] = useState('Checking API…')
  const [query, setQuery] = useState('')
  const [suggestions, setSuggestions] = useState([])
  const [result, setResult] = useState(null)
  const [submittedQuery, setSubmittedQuery] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    getHealth().then((data) => setApiStatus(data.status === 'ok' ? 'API connected' : 'API unavailable'))
      .catch(() => setApiStatus('API unavailable — start the backend on port 8000'))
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
      setResult(await askQuestion(cleanQuery))
    } catch (requestError) {
      setError(requestError.message || 'Something went wrong. Please try again.')
    } finally {
      setLoading(false)
    }
  }

  function handleSubmit(event) {
    event.preventDefault()
    submitQuestion()
  }

  return (
    <main className="page">
      <header className="site-header">
        <a className="brand" href="/" aria-label="Legal Lens home"><span className="brand-mark">LL</span><span>Legal Lens</span></a>
        <div className="connection" role="status"><span className={`status-dot ${apiStatus === 'API connected' ? 'online' : ''}`} />{apiStatus}</div>
      </header>
      <section className="hero" aria-labelledby="page-title">
        <p className="eyebrow">Legal guidance for India</p>
        <h1 id="page-title">Understand your next step.</h1>
        <p className="intro">Ask a question about an Indian legal process. Get clear steps, useful documents and the right authority to contact.</p>
      </section>

      <section className="search-panel" aria-label="Ask a legal question">
        <form onSubmit={handleSubmit}>
          <label htmlFor="question">What would you like help with?</label>
          <textarea id="question" rows="3" maxLength="300" minLength="3" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="For example: How do I file an RTI online?" />
          <div className="form-footer"><span>{query.length}/300 characters</span><button className="submit-button" type="submit" disabled={loading || query.trim().length < 3 || query.length > 300}>{loading ? 'Checking…' : 'Get guidance'} <span aria-hidden="true">→</span></button></div>
        </form>
        {suggestions.length > 0 && <div className="suggestions"><h2>Questions to get started</h2><div className="chip-list">{suggestions.map((item) => <button className="chip" key={item} disabled={loading} onClick={() => submitQuestion(item)}>{item}</button>)}</div></div>}
      </section>

      {loading && <p className="loading" role="status"><span className="spinner" /> Looking for relevant guidance…</p>}
      {error && <div className="error-box" role="alert"><p>{error}</p><button className="secondary-button" onClick={() => submitQuestion(submittedQuery)}>Retry</button></div>}
      {result && <AnswerCard query={submittedQuery} result={result} onAsk={submitQuestion} />}

      <footer className="disclaimer">{result?.disclaimer || 'General information, not legal advice. Consult a qualified advocate for your case.'}</footer>
    </main>
  )
}
