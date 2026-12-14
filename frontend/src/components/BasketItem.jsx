import { useEffect, useState } from 'react'
import { formatPack, formatPrice } from '../utils/format'

/** One basket row. Quantity is validated 1-99; unit price comes from the planner response (if any). */
function BasketItem({ product, quantity, line, onQuantity, onRemove }) {
  const unavailable = line === null
  // Local draft so the box can be emptied while retyping; only valid whole numbers 1-99 are committed.
  const [draft, setDraft] = useState(String(quantity))
  useEffect(() => setDraft(String(quantity)), [quantity])
  const change = (text) => {
    setDraft(text)
    const n = Number(text)
    if (text.trim() !== '' && Number.isInteger(n) && n >= 1 && n <= 99) onQuantity(n)
  }
  return (
    <li className="d-flex flex-wrap align-items-center justify-content-between gap-2 py-2 border-bottom">
      <div className="me-auto">
        <div className="fw-semibold">{product.name}</div>
        <div className="small text-muted">
          {product.brand} &middot; {formatPack(product)}
          {line && ` · ${formatPrice(line.unit_price)} each on ${line.platform}`}
          {unavailable && ' · not available on any platform'}
        </div>
      </div>
      <input
        type="number"
        min="1"
        max="99"
        step="1"
        className="form-control form-control-sm"
        style={{ width: '5rem' }}
        aria-label={`Quantity for ${product.name}`}
        value={draft}
        onChange={(e) => change(e.target.value)}
        onBlur={() => setDraft(String(quantity))}
      />
      <button type="button" className="btn btn-outline-danger btn-sm" onClick={onRemove} aria-label={`Remove ${product.name}`}>
        Remove
      </button>
    </li>
  )
}

export default BasketItem
