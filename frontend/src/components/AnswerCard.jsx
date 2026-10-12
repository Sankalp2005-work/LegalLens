import { useState } from 'react'
import { sendFeedback } from '../api.js'
import SuggestionChips from './SuggestionChips.jsx'

function SourceLink({ source }) {
  const url = source.match(/https?:\/\/\S+/i)?.[0]
  return url ? <a href={url} target="_blank" rel="noreferrer">{source}</a> : source
}

export default function AnswerCard({ query, result, onAsk, loading }) {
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
      {answer && <>
        <p className="summary">{answer.summary}</p>
        {answer.steps?.length > 0 && <section><h3>What you can do</h3><ol>{answer.steps.map((step, index) => <li key={`${index}-${step}`}>{step}</li>)}</ol></section>}
        {answer.documents?.length > 0 && <section><h3>Useful documents</h3><ul>{answer.documents.map((item) => <li key={item}>{item}</li>)}</ul></section>}
        {answer.authority && <section><h3>Who to contact</h3><p>{answer.authority}</p></section>}
        {answer.warnings?.length > 0 && <section className="warning-box"><h3>Keep in mind</h3><ul>{answer.warnings.map((item) => <li key={item}>{item}</li>)}</ul></section>}
        {result.sources?.length > 0 && <section><h3>Sources</h3><ul>{result.sources.map((source) => <li key={source}><SourceLink source={source} /></li>)}</ul></section>}
      </>}

      {result.suggestions?.length > 0 && <section className="suggestion-list"><h3>Did you mean?</h3><SuggestionChips items={result.suggestions} onSelect={onAsk} disabled={loading} /></section>}
      {result.related_questions?.length > 0 && <section className="related"><h3>Related questions</h3><SuggestionChips items={result.related_questions} onSelect={onAsk} disabled={loading} /></section>}

      {canVote && <div className="feedback-row">
        <span>Was this helpful?</span>
        <button type="button" aria-label="Helpful" disabled={feedbackBusy} onClick={() => vote('up')}>👍</button>
        <button type="button" aria-label="Not helpful" disabled={feedbackBusy} onClick={() => vote('down')}>👎</button>
        {feedback && <small role="status">{feedback}</small>}
      </div>}
    </article>
  )
}
