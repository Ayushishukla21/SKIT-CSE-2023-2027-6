import { Link } from 'react-router-dom'
import PriceStatusBadge from './PriceStatusBadge'
import { formatPrice } from '../utils/format'
import { entryStatus } from '../utils/priceStatus'

/** Backend price drops (latest vs previous recorded price) + target alerts reached in this browser. */
function NotificationPanel({ drops, nameById, reached }) {
  const empty = drops.length === 0 && reached.length === 0
  return (
    <div className="sc-panel" aria-label="Notifications">
      <h3 className="h5">Notifications</h3>
      {empty && <p className="text-muted small mb-0" role="status">No price drops recorded and no target prices reached.</p>}
      <ul className="list-unstyled mb-0">
        {reached.map((a) => (
          <li key={`r-${a.id}`} className="py-2 border-bottom">
            <strong>{a.productName}</strong> reached your target of {formatPrice(a.target)}: now {formatPrice(a.currentPrice)}
            {a.platform ? ` on ${a.platform}` : ''}.
          </li>
        ))}
        {drops.map((d) => (
          <li key={`d-${d.product_id}-${d.platform_id}`} className="py-2 border-bottom">
            <Link to={`/compare/${d.product_id}`}>{nameById[d.product_id] || `Product ${d.product_id}`}</Link> dropped{' '}
            {d.drop_percent}% ({formatPrice(d.previous_price)} → {formatPrice(d.current_price)}) on platform {d.platform_id}
            <div>
              <PriceStatusBadge status={entryStatus({ available: true, price: d.current_price }, { data_source: d.source, last_updated: d.recorded_at })} source={d.source} updatedAt={d.recorded_at} showDetails />
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}

export default NotificationPanel
