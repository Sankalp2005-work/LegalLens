export default function SuggestionChips({ items = [], onSelect, disabled = false }) {
  return (
    <div className="chip-list">
      {items.map((item) => (
        <button className="chip" key={item} type="button" disabled={disabled} onClick={() => onSelect(item)}>
          {item}
        </button>
      ))}
    </div>
  )
}
