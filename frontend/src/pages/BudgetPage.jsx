import { useMemo, useState } from 'react'
import BasketItem from '../components/BasketItem'
import BudgetSummary from '../components/BudgetSummary'
import ErrorMessage from '../components/ErrorMessage'
import EmptyState from '../components/EmptyState'
import LoadingSpinner from '../components/LoadingSpinner'
import { getProducts, planBasket } from '../services/api'
import { useApi } from '../hooks/useApi'
import { useDebounce } from '../hooks/useDebounce'
import { useLocalStorage } from '../hooks/useLocalStorage'

const validBasket = (v) => Array.isArray(v) && v.every((i) => Number.isInteger(i.productId) && Number.isInteger(i.quantity) && i.quantity >= 1 && i.quantity <= 99)

export function parseBudget(text) {
  if (text === '' || text == null) return { value: null, error: null }
  const n = Number(text)
  if (!Number.isFinite(n) || n <= 0 || n >= 1e9) return { value: null, error: 'Budget must be a positive number.' }
  return { value: n, error: null }
}

function BudgetPage() {
  const [basket, setBasket] = useLocalStorage('sc.basket', [], validBasket)
  const [budgetText, setBudgetText] = useLocalStorage('sc.budget', '', (v) => typeof v === 'string')
  const [pick, setPick] = useState('')

  const products = useApi(() => getProducts({ page: 1, per_page: 50 }), [])
  const byId = useMemo(() => Object.fromEntries((products.data ? products.data.products : []).map((p) => [p.id, p])), [products.data])

  const budget = parseBudget(budgetText)
  const planKey = useDebounce(`${basket.map((i) => `${i.productId}:${i.quantity}`).join(',')}|${budget.value ?? ''}`, 350)
  const items = basket.length > 0 && !budget.error
  const plan = useApi(() => planBasket(basket, budget.value ?? undefined), [planKey], { enabled: items })

  const add = () => {
    const id = Number(pick)
    if (!id || basket.some((i) => i.productId === id)) return
    setBasket([...basket, { productId: id, quantity: 1 }])
    setPick('')
  }
  const remaining = (products.data ? products.data.products : []).filter((p) => !basket.some((i) => i.productId === p.id))
  const lineFor = (id) => {
    if (!plan.data) return undefined
    const line = plan.data.split_basket.items.find((i) => i.product_id === id)
    return line || (plan.data.split_basket.unavailable_product_ids.includes(id) ? null : undefined)
  }

  return (
    <div className="container py-4">
      <h1 className="h3">Budget Planner</h1>
      <p className="text-muted">Build a basket and see the cheapest way to buy it. Your basket is saved in this browser.</p>

      <div className="row g-4">
        <div className="col-lg-6">
          <div className="sc-panel">
            <label htmlFor="budget" className="form-label fw-semibold">Budget (₹)</label>
            <input
              id="budget" type="text" inputMode="decimal" className={`form-control mb-1${budget.error ? ' is-invalid' : ''}`}
              placeholder="Optional, e.g. 500" value={budgetText} onChange={(e) => setBudgetText(e.target.value)}
              aria-describedby="budget-error" maxLength={10}
            />
            <div id="budget-error" className="invalid-feedback" role="alert">{budget.error}</div>

            <div className="d-flex gap-2 mt-3">
              <select className="form-select" aria-label="Product to add" value={pick} onChange={(e) => setPick(e.target.value)} disabled={products.loading}>
                <option value="">{products.loading ? 'Loading products...' : 'Choose a product'}</option>
                {remaining.map((p) => (<option key={p.id} value={p.id}>{p.name} ({p.quantity}{p.unit})</option>))}
              </select>
              <button type="button" className="btn btn-forest" onClick={add} disabled={!pick}>Add</button>
            </div>
            {products.error && <div className="mt-2"><ErrorMessage message={products.error.message} onRetry={products.reload} /></div>}

            {basket.length === 0 ? (
              <div className="mt-3"><EmptyState icon="🧺" title="Your basket is empty" message="Add products to compare the total on each platform." /></div>
            ) : (
              <>
                <ul className="list-unstyled mt-3 mb-2">
                  {basket.map((i) =>
                    byId[i.productId] ? (
                      <BasketItem
                        key={i.productId} product={byId[i.productId]} quantity={i.quantity} line={lineFor(i.productId)}
                        onQuantity={(q) => setBasket(basket.map((b) => (b.productId === i.productId ? { ...b, quantity: q } : b)))}
                        onRemove={() => setBasket(basket.filter((b) => b.productId !== i.productId))}
                      />
                    ) : null
                  )}
                </ul>
                <button type="button" className="btn btn-link btn-sm p-0" onClick={() => setBasket([])}>Clear basket</button>
              </>
            )}
          </div>
        </div>

        <div className="col-lg-6">
          {!items && <p className="text-muted">{budget.error ? 'Fix the budget to see totals.' : 'Totals appear here once you add a product.'}</p>}
          {items && plan.loading && <LoadingSpinner label="Calculating basket..." />}
          {items && !plan.loading && plan.error && (
            <ErrorMessage
              message={plan.error.code === 'MOCK_UNSUPPORTED' ? plan.error.message : `Could not calculate the basket: ${plan.error.message}`}
              onRetry={plan.reload}
            />
          )}
          {items && !plan.loading && plan.data && <BudgetSummary plan={plan.data} />}
        </div>
      </div>
    </div>
  )
}

export default BudgetPage
