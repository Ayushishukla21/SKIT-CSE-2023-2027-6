import { useState } from 'react'
import PlatformSelector from './PlatformSelector'

export function validateAlert({ productId, target }, existing = [], platformId = '') {
  if (!productId) return 'Choose a product.'
  const n = Number(target)
  if (String(target).trim() === '' || !Number.isFinite(n) || n <= 0) return 'Enter a target price greater than 0.'
  if (n > 99999) return 'Target price is too large.'
  if (existing.some((a) => a.productId === Number(productId) && String(a.platformId || '') === String(platformId) && a.target === n)) {
    return 'You already have this alert.'
  }
  return null
}

/** Creates a target-price alert. Alerts are stored in this browser only (no backend alert storage exists). */
function AlertForm({ products, existing, onCreate }) {
  const [productId, setProductId] = useState('')
  const [platformId, setPlatformId] = useState('')
  const [target, setTarget] = useState('')
  const [error, setError] = useState(null)

  const submit = (e) => {
    e.preventDefault()
    const problem = validateAlert({ productId, target }, existing, platformId)
    setError(problem)
    if (problem) return
    const product = products.find((p) => p.id === Number(productId))
    onCreate({ productId: product.id, productName: product.name, platformId: platformId ? Number(platformId) : null, target: Number(target) })
    setTarget('')
  }

  return (
    <form className="sc-panel" onSubmit={submit} noValidate aria-label="Create price alert">
      <h3 className="h5">New target-price alert</h3>
      <div className="mb-2">
        <label htmlFor="alert-product" className="form-label small mb-1">Product</label>
        <select id="alert-product" className="form-select" value={productId} onChange={(e) => setProductId(e.target.value)}>
          <option value="">Choose a product</option>
          {products.map((p) => (<option key={p.id} value={p.id}>{p.name} ({p.quantity}{p.unit})</option>))}
        </select>
      </div>
      <div className="mb-2">
        <label className="form-label small mb-1">Platform</label>
        <div><PlatformSelector value={platformId} onChange={setPlatformId} label="Alert platform" allLabel="Any platform (lowest)" /></div>
      </div>
      <div className="mb-3">
        <label htmlFor="alert-target" className="form-label small mb-1">Alert me at or below (₹)</label>
        <input id="alert-target" type="text" inputMode="decimal" className={`form-control${error ? ' is-invalid' : ''}`} value={target} onChange={(e) => setTarget(e.target.value)} maxLength={9} />
        {error && <div className="invalid-feedback d-block" role="alert">{error}</div>}
      </div>
      <button type="submit" className="btn btn-forest w-100">Create alert</button>
    </form>
  )
}

export default AlertForm
