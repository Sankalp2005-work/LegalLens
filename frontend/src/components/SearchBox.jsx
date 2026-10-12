import { useEffect, useState } from 'react'
import SuggestionChips from './SuggestionChips.jsx'

const DEBOUNCE_MS = 300
const MAX_MATCHES = 7

export default function SearchBox({ query, onChange, onSubmit, sampleQuestions, history, loading }) {
  const [matches, setMatches] = useState([])
  const [activeIndex, setActiveIndex] = useState(-1)
  const [dropdownOpen, setDropdownOpen] = useState(false)
  const [userIsTyping, setUserIsTyping] = useState(false)

  useEffect(() => {
    const needle = query.trim().toLocaleLowerCase()
    if (!userIsTyping || loading || needle.length < 2) {
      setMatches([])
      setDropdownOpen(false)
      setActiveIndex(-1)
      return undefined
    }

    const timer = window.setTimeout(() => {
      const seen = new Set()
      const candidates = [
        ...history.map((item) => ({ query: item.query, kind: 'Past question' })),
        ...sampleQuestions.map((question) => ({ query: question, kind: 'Example question' })),
      ]
      const filtered = candidates.filter((item) => {
        const key = item.query.trim().toLocaleLowerCase()
        if (!key.includes(needle) || key === needle || seen.has(key)) return false
        seen.add(key)
        return true
      }).slice(0, MAX_MATCHES)
      setMatches(filtered)
      setDropdownOpen(filtered.length > 0)
      setActiveIndex(-1)
    }, DEBOUNCE_MS)

    return () => window.clearTimeout(timer)
  }, [history, loading, query, sampleQuestions, userIsTyping])

  function chooseQuestion(value) {
    setDropdownOpen(false)
    setUserIsTyping(false)
    setActiveIndex(-1)
    onSubmit(value)
  }

  function submitCurrent() {
    setDropdownOpen(false)
    setUserIsTyping(false)
    setActiveIndex(-1)
    onSubmit()
  }

  function handleKeyDown(event) {
    if (event.key === 'Escape') {
      setDropdownOpen(false)
      setActiveIndex(-1)
      return
    }
    if (dropdownOpen && matches.length && event.key === 'ArrowDown') {
      event.preventDefault()
      setActiveIndex((index) => (index + 1) % matches.length)
      return
    }
    if (dropdownOpen && matches.length && event.key === 'ArrowUp') {
      event.preventDefault()
      setActiveIndex((index) => (index <= 0 ? matches.length - 1 : index - 1))
      return
    }
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      if (dropdownOpen && activeIndex >= 0) chooseQuestion(matches[activeIndex].query)
      else submitCurrent()
    }
  }

  return (
    <section className="search-panel" aria-label="Ask a legal question">
      <form onSubmit={(event) => { event.preventDefault(); submitCurrent() }}>
        <label htmlFor="question">What would you like help with?</label>
        <div className="question-field">
          <textarea
            id="question"
            rows="3"
            maxLength="300"
            minLength="3"
            value={query}
            onChange={(event) => { onChange(event.target.value); setUserIsTyping(true); setDropdownOpen(true) }}
            onKeyDown={handleKeyDown}
            placeholder="For example: How do I file an RTI online?"
            aria-describedby="question-hint"
            aria-autocomplete="list"
            aria-expanded={dropdownOpen}
            aria-controls="query-suggestions"
            aria-activedescendant={activeIndex >= 0 ? `query-option-${activeIndex}` : undefined}
          />
          {dropdownOpen && matches.length > 0 && <ul className="query-dropdown" id="query-suggestions" role="listbox" aria-label="Matching questions">
            {matches.map((item, index) => <li key={`${item.kind}-${item.query}`}>
              <button
                className={`query-option ${index === activeIndex ? 'query-option-active' : ''}`}
                id={`query-option-${index}`}
                type="button"
                role="option"
                aria-selected={index === activeIndex}
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => chooseQuestion(item.query)}
              >
                <span>{item.query}</span><small>{item.kind}</small>
              </button>
            </li>)}
          </ul>}
        </div>
        <div className="form-footer">
          <span id="question-hint">{query.length}/300 characters · Enter to send · Shift+Enter for a new line</span>
          <button className="submit-button" type="submit" disabled={loading || query.trim().length < 3 || query.length > 300}>
            {loading ? 'Checking…' : 'Get guidance'} <span aria-hidden="true">→</span>
          </button>
        </div>
      </form>
      {sampleQuestions.length > 0 && <div className="suggestions">
        <h2>Questions to get started</h2>
        <SuggestionChips items={sampleQuestions} onSelect={chooseQuestion} disabled={loading} />
      </div>}
    </section>
  )
}
