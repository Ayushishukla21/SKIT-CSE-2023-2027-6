import PriceStatusBadge from './PriceStatusBadge'
import { entrySource, entryStatus, entryUpdatedAt } from '../utils/priceStatus'

function PlatformPriceCard({ entry, isBest, meta }) {
  const status = entryStatus(entry, meta)
  const cardClass = `sc-platform-card${isBest ? ' is-best' : ''}${!entry.available ? ' is-unavailable' : ''}${
    entry.noData ? ' is-nodata' : ''
  }`

  return (
    <div className={cardClass}>
      <div className="d-flex justify-content-between align-items-start mb-2">
        <h4 className="h6 mb-0">{entry.platform}</h4>
        {isBest && entry.available && <span className="sc-best-tag">Best Price</span>}
      </div>

      {entry.available && entry.price != null ? (
        <p className="h5 mb-1" style={{ color: 'var(--sc-forest)' }}>
          &#8377;{Number(entry.price).toFixed(2)}
        </p>
      ) : entry.noData ? (
        <p className="h6 text-muted mb-1">No data yet</p>
      ) : (
        <p className="h6 text-muted mb-1">Unavailable</p>
      )}

      <div className="mt-1">
        <PriceStatusBadge
          status={status}
          source={status === 'UNAVAILABLE' ? null : entrySource(entry, meta)}
          updatedAt={status === 'UNAVAILABLE' ? null : entryUpdatedAt(entry, meta)}
          showDetails
        />
      </div>

      {entry.offer && (
        <span className="sc-offer-tag d-inline-block mt-1">
          {entry.offer.title}
          {entry.offer.discount_amount != null ? ` (₹${Number(entry.offer.discount_amount).toFixed(2)} off)` : ''}
          {entry.offer.description ? ` — ${entry.offer.description}` : ''}
        </span>
      )}
    </div>
  )
}

export default PlatformPriceCard