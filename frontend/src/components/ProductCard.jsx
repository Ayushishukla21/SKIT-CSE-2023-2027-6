import { Link } from 'react-router-dom'
import PriceStatusBadge from './PriceStatusBadge'
import { formatPrice } from '../utils/format'

/** `pricing` (optional) comes from summarizeComparison(); without it the card is the plain catalogue card. */
function ProductCard({ product, pricing }) {
  const initials = product.name.charAt(0).toUpperCase()

  return (
    <div className="sc-product-card p-3">
      <div className="sc-product-thumb mb-3">
        {product.image_url ? <img src={product.image_url} alt={product.name} className="img-fluid" /> : <span>{initials}</span>}
      </div>

      <span className="badge sc-category-badge mb-2">{product.category}</span>

      <h3 className="h6 mb-1">{product.name}</h3>
      <p className="text-muted small mb-2">
        {product.brand} &middot; {product.quantity}
        {product.unit}
      </p>

      {pricing && (
        <div className="sc-card-price mb-2" aria-live="polite">
          {pricing.loading && <span className="text-muted small">Loading price...</span>}
          {!pricing.loading && pricing.error && <span className="text-muted small">Price unavailable right now</span>}
          {!pricing.loading && !pricing.error && pricing.price != null && (
            <>
              <div className="h5 mb-0">{formatPrice(pricing.price)}</div>
              <div className="small text-muted mb-1">lowest on {pricing.platform}</div>
              <PriceStatusBadge status={pricing.status} source={pricing.source} updatedAt={pricing.updatedAt} />
              {pricing.saving > 0 && <div className="small mt-1">Save up to {formatPrice(pricing.saving)}</div>}
            </>
          )}
          {!pricing.loading && !pricing.error && pricing.price == null && <PriceStatusBadge status="UNAVAILABLE" />}
        </div>
      )}

      <Link to={`/compare/${product.id}`} className="btn btn-outline-forest btn-sm w-100 mt-2">
        Compare Prices
      </Link>
    </div>
  )
}

export default ProductCard
