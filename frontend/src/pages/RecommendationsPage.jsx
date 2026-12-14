import { useSearchParams } from 'react-router-dom'
import RecommendationCard from '../components/RecommendationCard'
import ErrorMessage from '../components/ErrorMessage'
import LoadingSpinner from '../components/LoadingSpinner'
import EmptyState from '../components/EmptyState'
import { getProducts, getRecommendations } from '../services/api'
import { useApi } from '../hooks/useApi'

function RecommendationsPage() {
  const [params, setParams] = useSearchParams()
  const selected = params.get('product') || ''
  const products = useApi(() => getProducts({ page: 1, per_page: 50 }), [])
  const rec = useApi(() => getRecommendations(selected), [selected], { enabled: Boolean(selected) })

  return (
    <div className="container py-4">
      <h1 className="h3">Smart Recommendations</h1>
      <p className="text-muted">Pick a product to see where to buy it, whether now is a good time, and cheaper alternatives. Every reason comes from recorded prices.</p>

      <label htmlFor="rec-product" className="form-label fw-semibold">Product</label>
      <select
        id="rec-product" className="form-select mb-4" style={{ maxWidth: '28rem' }} value={selected}
        onChange={(e) => setParams(e.target.value ? { product: e.target.value } : {})} disabled={products.loading}
      >
        <option value="">{products.loading ? 'Loading products...' : 'Choose a product'}</option>
        {(products.data ? products.data.products : []).map((p) => (
          <option key={p.id} value={p.id}>{p.name} ({p.quantity}{p.unit})</option>
        ))}
      </select>
      {products.error && <ErrorMessage message={products.error.message} onRetry={products.reload} />}

      {!selected && !products.error && <EmptyState icon="💡" title="Choose a product" message="Recommendations appear here." />}
      {selected && rec.loading && <LoadingSpinner label="Loading recommendation..." />}
      {selected && !rec.loading && rec.error && (
        rec.error.code === 'MOCK_UNSUPPORTED' ? (
          <p className="text-muted">{rec.error.message}</p>
        ) : ['PRODUCT_NOT_FOUND', 'INVALID_PRODUCT_ID'].includes(rec.error.code) ? (
          <EmptyState icon="❓" title="Product not found" message="Choose a product from the list." />
        ) : (
          <ErrorMessage message={rec.error.message} onRetry={rec.reload} />
        )
      )}
      {selected && !rec.loading && rec.data && <RecommendationCard data={rec.data} />}
    </div>
  )
}

export default RecommendationsPage
