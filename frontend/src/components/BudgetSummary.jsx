import PriceStatusBadge from './PriceStatusBadge'
import { formatPrice, pluralize } from '../utils/format'
import { entryStatus } from '../utils/priceStatus'

/** Savings between complete platforms, from backend totals. Exported for tests. */
export function basketSavings(plan) {
  const complete = plan.platforms.filter((p) => p.complete)
  const cheapest = plan.cheapest_single_platform
  const result = { acrossPlatforms: null, splitExtra: null }
  if (cheapest && complete.length > 1) {
    result.acrossPlatforms = Math.max(...complete.map((p) => p.total)) - cheapest.total
  }
  if (cheapest && plan.split_basket.total != null && plan.split_basket.total < cheapest.total) {
    result.splitExtra = cheapest.total - plan.split_basket.total
  }
  return result
}

function BudgetLine({ label, check }) {
  if (!check) return null
  return (
    <p className={`mb-0 small ${check.within_budget ? 'text-success' : 'text-danger'}`} role="status">
      {check.within_budget
        ? `${label}: within budget, ${formatPrice(check.remaining)} remaining.`
        : `${label}: over budget by ${formatPrice(Math.abs(check.remaining))}.`}
    </p>
  )
}

function BudgetSummary({ plan }) {
  const { cheapest_single_platform: cheapest, split_basket: split, platforms, budget, meta } = plan
  const savings = basketSavings(plan)
  const totalItems = split.items.length + split.unavailable_product_ids.length
  const status = entryStatus({ available: true, price: 1 }, meta)

  return (
    <div className="sc-panel" data-testid="budget-summary">
      <div className="d-flex justify-content-between align-items-start gap-2 mb-2">
        <h3 className="h5 mb-0">Basket summary</h3>
        <PriceStatusBadge status={status} source={meta && meta.data_source} showDetails />
      </div>

      {cheapest ? (
        <p className="mb-2">
          Cheapest single platform: <strong>{cheapest.platform}</strong> at <strong>{formatPrice(cheapest.total)}</strong>
        </p>
      ) : (
        <p className="mb-2 text-danger" role="alert">
          No single platform has every item available, so a one-platform total is not possible.
        </p>
      )}
      {budget && <BudgetLine label="One platform" check={budget.single_platform} />}

      {split.total != null ? (
        <p className="mt-3 mb-1">
          Buying each item where it is cheapest: <strong>{formatPrice(split.total)}</strong>
          <span className="small text-muted"> ({pluralize(new Set(split.items.map((i) => i.platform_id)).size, 'platform')})</span>
        </p>
      ) : (
        <p className="mt-3 mb-1 text-danger small" role="alert">
          Split-basket total is not available: some items are not sold anywhere right now.
        </p>
      )}
      {budget && <BudgetLine label="Split basket" check={budget.split_basket} />}

      {(savings.acrossPlatforms > 0 || savings.splitExtra > 0) && (
        <p className="small mt-2 mb-2">
          {savings.acrossPlatforms > 0 && <>Estimated saving vs the dearest complete platform: <strong>{formatPrice(savings.acrossPlatforms)}</strong>. </>}
          {savings.splitExtra > 0 && <>Splitting saves a further <strong>{formatPrice(savings.splitExtra)}</strong>.</>}
        </p>
      )}

      <div className="table-responsive mt-3">
        <table className="table table-sm align-middle mb-1">
          <thead>
            <tr><th>Platform</th><th>Total</th><th>Items found</th></tr>
          </thead>
          <tbody>
            {platforms.map((p) => (
              <tr key={p.platform_id}>
                <td>{p.platform}</td>
                <td>{p.complete ? formatPrice(p.total) : <span className="text-muted">Incomplete</span>}</td>
                <td>{p.items_found} of {totalItems}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small text-muted mb-0">Totals use current listed prices only. Offers and delivery fees are not included.</p>
    </div>
  )
}

export default BudgetSummary
