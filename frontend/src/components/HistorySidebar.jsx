import { groupHistoryItems } from '../hooks/useHistory.js'

function timeLabel(timestamp) {
  const date = new Date(timestamp)
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
}

export default function HistorySidebar({ items, isOpen, onSelect, onClose, onDelete, onClear }) {
  const groups = groupHistoryItems(items)

  function clearAll() {
    if (typeof window !== 'undefined' && window.confirm('Clear all saved search history?')) onClear()
  }

  return (
    <>
      {isOpen && <button className="sidebar-backdrop" type="button" aria-label="Close search history" onClick={onClose} />}
      <aside className={`history-sidebar ${isOpen ? 'sidebar-open' : ''}`} aria-label="Search history">
        <div className="sidebar-heading">
          <div><p className="eyebrow">Your searches</p><h2>Recent questions</h2></div>
          <button className="sidebar-close" type="button" onClick={onClose} aria-label="Close history">×</button>
        </div>
        {groups.length === 0 ? (
          <p className="history-empty">Questions you ask will appear here.</p>
        ) : groups.map(([label, groupItems]) => <section className="history-group" key={label}>
          <h3>{label}</h3>
          <ul className="history-list">
            {groupItems.map((item) => <li className="history-row" key={item.id}>
              <button className="history-item" type="button" onClick={() => { onSelect(item.query); onClose() }}>
                <span>{item.title || item.query}</span><small>{timeLabel(item.timestamp)}</small>
              </button>
              <button className="history-delete" type="button" aria-label={`Delete ${item.query} from history`} onClick={() => onDelete(item.id)}>×</button>
            </li>)}
          </ul>
        </section>)}
        {items.length > 0 && <button className="clear-history" type="button" onClick={clearAll}>Clear all</button>}
      </aside>
    </>
  )
}
