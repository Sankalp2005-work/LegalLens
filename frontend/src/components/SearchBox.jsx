import SuggestionChips from './SuggestionChips.jsx'

export default function SearchBox({ query, onChange, onSubmit, suggestions, loading }) {
  function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      onSubmit()
    }
  }

  return (
    <section className="search-panel" aria-label="Ask a legal question">
      <form onSubmit={(event) => { event.preventDefault(); onSubmit() }}>
        <label htmlFor="question">What would you like help with?</label>
        <textarea
          id="question"
          rows="3"
          maxLength="300"
          minLength="3"
          value={query}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="For example: How do I file an RTI online?"
          aria-describedby="question-hint"
        />
        <div className="form-footer">
          <span id="question-hint">{query.length}/300 characters · Enter to send · Shift+Enter for a new line</span>
          <button className="submit-button" type="submit" disabled={loading || query.trim().length < 3 || query.length > 300}>
            {loading ? 'Checking…' : 'Get guidance'} <span aria-hidden="true">→</span>
          </button>
        </div>
      </form>
      {suggestions.length > 0 && (
        <div className="suggestions">
          <h2>Questions to get started</h2>
          <SuggestionChips items={suggestions} onSelect={onSubmit} disabled={loading} />
        </div>
      )}
    </section>
  )
}
