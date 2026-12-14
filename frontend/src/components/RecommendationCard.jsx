import { Link } from 'react-router-dom'
import PriceStatusBadge from './PriceStatusBadge'
import { formatPrice, formatPack } from '../utils/format'
import { entryStatus } from '../utils/priceStatus'

/** Builds plain-language reasons from backend fields only. Exported for tests. */
export function buildReasons(rec) {
  const reasons = []
  if (rec.best_platform && rec.lowest_price != null) {
    reasons.push(`${rec.best_platform} currently has the lowest price: ${formatPrice(rec.lowest_price)}.`)
  } else {
    reasons.push('No platform has a current price for this product, so there is nothing to recommend yet.')
  }
  if (rec.at_recorded_low === true) {
    reasons.push(`This matches the lowest price recorded so far (${formatPrice(rec.recorded_low)}), so it is a good time to buy.`)
  } else if (rec.at_recorded_low === false) {
    reasons.push(`The lowest price recorded so far was ${formatPrice(rec.recorded_low)}, so the price has been lower before.`)
  } else if (rec.best_platform) {
    reasons.push('There is not enough price history yet to say whether this is a good time to buy.')
  }
  return reasons
}

function RecommendationCard({ data }) {
  const status = entryStatus({ available: data.lowest_price != null, price: data.lowest_price }, data.meta)
  const alternatives = data.alternatives || []

  return (
    <div className="sc-panel" data-testid="recommendation-card">
      <div className="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-2">
        <div>
          <h3 className="h5 mb-0">{data.product.name}</h3>
          <p className="small text-muted mb-0">
            {data.product.brand} &middot; {formatPack(data.product)}
          </p>
        </div>
        <PriceStatusBadge status={status} source={data.meta && data.meta.data_source} updatedAt={data.meta && data.meta.last_updated} showDetails />
      </div>

      {data.best_platform && (
        <p className="mb-2">
          <span className="text-muted small">Recommended platform</span>
          <br />
          <strong>{data.best_platform}</strong> at <strong>{formatPrice(data.lowest_price)}</strong>
        </p>
      )}

      <h4 className="h6">Why</h4>
      <ul className="small mb-3">
        {buildReasons(data).map((r) => (
          <li key={r}>{r}</li>
        ))}
      </ul>

      <h4 className="h6">Better value alternatives</h4>
      {alternatives.length === 0 ? (
        <p className="small text-muted mb-0">No cheaper-per-unit alternative of the same kind exists in the catalogue.</p>
      ) : (
        <ul className="small mb-0">
          {alternatives.map((a) => (
            <li key={a.product.id}>
              <Link to={`/compare/${a.product.id}`}>
                {a.product.name} ({formatPack(a.product)})
              </Link>{' '}
              costs {a.unit_saving_percent}% less per unit: {formatPrice(a.lowest_price)} on {a.best_platform}.
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export default RecommendationCard
