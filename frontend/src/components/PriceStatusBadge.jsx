import { formatDate } from '../utils/date'
import { sourceLabel } from '../utils/priceStatus'

const COPY = {
  LIVE: 'Real observation, updated within the last 24 hours.',
  DEMO: 'Sample data. Not a real shop price.',
  STALE: 'Real observation, but older than 24 hours. It may have changed.',
  UNAVAILABLE: 'Not available on this platform right now.'
}

/** The single way a price's status is shown. Text, not colour alone, carries the meaning. */
function PriceStatusBadge({ status, source, updatedAt, showDetails = false }) {
  const when = updatedAt ? formatDate(updatedAt) : null
  const title = [COPY[status], source ? `Source: ${sourceLabel(source)}` : null, when ? `Updated ${when}` : null]
    .filter(Boolean)
    .join(' ')
  return (
    <span className="d-inline-flex flex-wrap align-items-center gap-1">
      <span className={`badge sc-status sc-status-${status.toLowerCase()}`} title={title} data-testid="price-status">
        {status}
      </span>
      {showDetails && source && <span className="small text-muted">{sourceLabel(source)}</span>}
      {showDetails && when && <span className="small text-muted">· {when}</span>}
    </span>
  )
}

export default PriceStatusBadge
