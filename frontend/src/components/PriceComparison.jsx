import PlatformPriceCard from './PlatformPriceCard'
import StatCard from './StatCard'
import DemoBadge from './DemoBadge'
import EmptyState from './EmptyState'
import PriceHistory from './PriceHistory'
import PricePrediction from './PricePrediction'
import RecommendationCard from './RecommendationCard'
import ErrorMessage from './ErrorMessage'
import { getRecommendations } from '../services/api'
import { useApi } from '../hooks/useApi'
import { sourceLabel } from '../utils/priceStatus'

// Fixed platform seed from docs/DATA_SCHEMA.md section 2 (platforms table).
// Used only to keep all four platform slots visible in the UI even if the
// backend response for this product is missing an entry for one of them —
// this is a display concern only, it never invents a price or a summary
// value that the backend didn't provide.
const KNOWN_PLATFORMS = [
  { id: 1, name: 'Blinkit' },
  { id: 2, name: 'Zepto' },
  { id: 3, name: 'Instamart' },
  { id: 4, name: 'Flipkart Minutes' }
]

function buildPlatformSlots(prices) {
  const byPlatformId = new Map((prices || []).map((entry) => [entry.platform_id, entry]))

  return KNOWN_PLATFORMS.map((platform) => {
    const entry = byPlatformId.get(platform.id)
    if (entry) return entry

    // Platform wasn't in the API response at all — render it as a
    // distinct "no data" slot rather than silently hiding it.
    return {
      platform_id: platform.id,
      platform: platform.name,
      price: null,
      currency: 'INR',
      available: false,
      offer: null,
      noData: true
    }
  })
}

export function formatDate(isoString) {
  if (!isoString) return null

  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) return null

  const day = String(date.getDate()).padStart(2, '0')
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
  const month = months[date.getMonth()]
  const year = date.getFullYear()

  let hours = date.getHours()
  const minutes = String(date.getMinutes()).padStart(2, '0')
  const period = hours >= 12 ? 'PM' : 'AM'
  hours = hours % 12
  if (hours === 0) hours = 12
  const hoursStr = String(hours).padStart(2, '0')

  return `${day} ${month} ${year}, ${hoursStr}:${minutes} ${period}`
}

function formatPrice(value) {
  return value == null || Number.isNaN(Number(value)) ? '—' : `₹${Number(value).toFixed(2)}`
}

function PriceInsights({ summary, meta, pincode }) {
  const { lowest_price: low, highest_price: high, potential_saving: saving, best_platform: best } = summary
  const percent = high > 0 && saving != null ? ((saving / high) * 100).toFixed(1) : null
  return (
    <ul className="small mb-0" aria-label="Price insights">
      {best && low != null && <li>Cheapest now: {best} at {formatPrice(low)}.</li>}
      {percent !== null && saving > 0 && <li>Choosing it over the dearest platform saves {formatPrice(saving)} ({percent}%).</li>}
      {saving === 0 && <li>Every available platform charges the same price.</li>}
      {meta && meta.data_source && <li>Source: {sourceLabel(meta.data_source)}{pincode ? `, delivery pincode ${pincode}` : ''}.</li>}
    </ul>
  )
}

function ProductRecommendation({ productId }) {
  const { data, error, loading, reload } = useApi(() => getRecommendations(productId), [productId])
  if (loading) return <p className="text-muted small mb-0">Loading recommendation...</p>
  if (error) {
    return error.code === 'MOCK_UNSUPPORTED' ? (
      <p className="text-muted small mb-0">Recommendations are not available in mock mode.</p>
    ) : (
      <ErrorMessage message={`Recommendation unavailable: ${error.message}`} onRetry={reload} />
    )
  }
  return <RecommendationCard data={data} />
}

function PriceComparison({ product, prices, summary, meta }) {
  const hasPrices = Array.isArray(prices) && prices.length > 0
  const platformSlots = hasPrices ? buildPlatformSlots(prices) : []
  const availableCount = platformSlots.filter((entry) => entry.available).length

  // Defensive default only — never invents values, just avoids a crash if
  // the API response is missing the summary object entirely.
  const safeSummary = summary || {
    lowest_price: null,
    highest_price: null,
    potential_saving: null,
    best_platform: null
  }

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-3">
        <div>
          <span className="badge sc-category-badge mb-2">{product.category}</span>
          <h2 className="h4 mb-1">
            {product.name} {product.quantity}
            {product.unit}
          </h2>
          <p className="text-muted mb-0">{product.brand}</p>
          {hasPrices && (
            <p className="small text-muted mb-0 mt-1">
              Available on {availableCount} of {KNOWN_PLATFORMS.length} platforms
            </p>
          )}
        </div>

        <div className="text-end">
          {meta && meta.data_source === 'demo' && <DemoBadge />}
          {meta && meta.last_updated && (
            <p className="small text-muted mt-2 mb-0">Last updated: {formatDate(meta.last_updated)}</p>
          )}
        </div>
      </div>

      {/* Summary — values come straight from the backend, never recalculated here */}
      <div className="row g-3 mb-4">
        <div className="col-6 col-md-3">
          <StatCard label="Lowest Price" value={formatPrice(safeSummary.lowest_price)} icon="⬇️" />
        </div>
        <div className="col-6 col-md-3">
          <StatCard label="Highest Price" value={formatPrice(safeSummary.highest_price)} icon="⬆️" />
        </div>
        <div className="col-6 col-md-3">
          <StatCard label="You Save" value={formatPrice(safeSummary.potential_saving)} icon="💰" accent="gold" />
        </div>
        <div className="col-6 col-md-3">
          <StatCard label="Best Platform" value={safeSummary.best_platform || '—'} icon="🏆" accent="gold" />
        </div>
      </div>

      {!hasPrices ? (
        <EmptyState
          icon="🛒"
          title="No pricing data yet"
          message="None of the platforms currently list this product."
        />
      ) : (
        <div className="row g-3">
          {platformSlots.map((entry) => (
            <div className="col-6 col-md-3" key={entry.platform_id}>
              <PlatformPriceCard entry={entry} meta={meta} isBest={entry.available && entry.platform === safeSummary.best_platform} />
            </div>
          ))}
        </div>
      )}

      {hasPrices && (
        <section className="mt-4" aria-label="Price insights and recommendation">
          <div className="row g-3">
            <div className="col-md-5">
              <div className="sc-panel h-100">
                <h3 className="h6">Price insights</h3>
                <PriceInsights summary={safeSummary} meta={meta} pincode={meta && meta.pincode} />
              </div>
            </div>
            <div className="col-md-7">
              <ProductRecommendation productId={product.id} />
            </div>
          </div>
        </section>
      )}

      <PriceHistory productId={product.id} />
      <PricePrediction product={product} prices={hasPrices ? platformSlots : undefined} bestPlatform={safeSummary.best_platform} />
    </div>
  )
}

export default PriceComparison