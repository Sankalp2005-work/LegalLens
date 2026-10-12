export default function HistorySidebar({ items, isOpen, onSelect, onClose }) {
  return (
    <>
      {isOpen && <button className="sidebar-backdrop" type="button" aria-label="Close search history" onClick={onClose} />}
      <aside className={`history-sidebar ${isOpen ? 'sidebar-open' : ''}`} aria-label="Search history">
        <div className="sidebar-heading">
          <div><p className="eyebrow">Your searches</p><h2>Recent questions</h2></div>
          <button className="sidebar-close" type="button" onClick={onClose} aria-label="Close history">×</button>
        </div>
        {items.length === 0 ? (
          <p className="history-empty">Questions you ask will appear here during this visit.</p>
        ) : (
          <ul className="history-list">
            {items.map((item) => (
              <li key={item.id}>
                <button className="history-item" type="button" onClick={() => { onSelect(item.query); onClose() }}>
                  <span>{item.title || item.query}</span><small>{item.time}</small>
                </button>
              </li>
            ))}
          </ul>
        )}
      </aside>
    </>
  )
}
