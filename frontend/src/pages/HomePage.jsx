import { useMemo } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import HeroSection from '../components/HeroSection'
import SearchBar from '../components/SearchBar'
import ProductGrid from '../components/ProductGrid'
import FeatureCard from '../components/FeatureCard'
import HowItWorks from '../components/HowItWorks'
import SourceStatusPanel from '../components/SourceStatusPanel'
import PriceStatusBadge from '../components/PriceStatusBadge'
import LoadingSpinner from '../components/LoadingSpinner'
import ErrorMessage from '../components/ErrorMessage'
import EmptyState from '../components/EmptyState'
import { getPriceDrops, getProducts } from '../services/api'
import { useApi } from '../hooks/useApi'
import { useComparisons } from '../hooks/useComparisons'
import { summarizeComparison } from '../utils/comparison'
import { formatPrice, pluralize } from '../utils/format'
import { entryStatus } from '../utils/priceStatus'

const FEATURES = [
  { icon: '⚡', title: 'Instant Comparison', description: 'One click shows the price on every platform, side by side.' },
  { icon: '🏷️', title: 'Honest Data Labels', description: 'Every price says whether it is live, demo or stale, and where it came from.' },
  { icon: '🎯', title: 'No Guesswork', description: 'We tell you the cheapest platform and exactly how much you save.' }
]

const QUICK_LINKS = [
  { to: '/compare', icon: '🛒', title: 'Compare prices', text: 'Search, filter and sort every product.' },
  { to: '/recommendations', icon: '💡', title: 'Recommendations', text: 'Where to buy, and cheaper alternatives.' },
  { to: '/budget', icon: '🧮', title: 'Budget planner', text: 'Find the cheapest basket within your budget.' },
  { to: '/alerts', icon: '🔔', title: 'Deals & alerts', text: 'Price drops and target-price alerts.' }
]

function HomePage() {
  const navigate = useNavigate()
  const products = useApi(() => getProducts({ page: 1, per_page: 50 }), [])
  const list = products.data ? products.data.products : []
  const ids = useMemo(() => list.map((p) => p.id), [list])
  const comparisons = useComparisons(ids)
  const drops = useApi(() => getPriceDrops({ minPercent: 1 }), [])

  const categories = useMemo(() => {
    const counts = {}
    list.forEach((p) => {
      if (p.category) counts[p.category] = (counts[p.category] || 0) + 1
    })
    return Object.entries(counts).sort(([a], [b]) => a.localeCompare(b))
  }, [list])

  // "Featured": products where platform prices differ the most, using the backend's own saving figure.
  const featured = useMemo(() => {
    const rows = list
      .map((product) => ({ product, pricing: comparisons.byId[product.id] ? summarizeComparison(comparisons.byId[product.id]) : null }))
      .filter((r) => r.pricing && r.pricing.price != null)
      .sort((a, b) => (b.pricing.saving || 0) - (a.pricing.saving || 0))
      .slice(0, 4)
    return { products: rows.map((r) => r.product), pricingById: Object.fromEntries(rows.map((r) => [r.product.id, r.pricing])) }
  }, [list, comparisons.byId])

  // Active offers that exist in the data (never invented).
  const offers = useMemo(() => {
    const out = []
    list.forEach((product) => {
      const data = comparisons.byId[product.id]
      if (!data) return
      data.prices.forEach((p) => {
        if (p.available && p.offer) out.push({ product, platform: p.platform, offer: p.offer, price: p.price, meta: data.meta })
      })
    })
    return out.slice(0, 4)
  }, [list, comparisons.byId])

  const nameById = Object.fromEntries(list.map((p) => [p.id, p.name]))
  const topDrops = drops.data ? drops.data.alerts.slice(0, 4) : []

  return (
    <div>
      <HeroSection />
      <SearchBar onSearch={(q) => navigate(`/compare?q=${encodeURIComponent(q)}`)} isSearching={false} query="" />

      <section className="container py-4" aria-label="Quick access">
        <div className="row g-3">
          {QUICK_LINKS.map((l) => (
            <div className="col-6 col-lg-3" key={l.to}>
              <Link to={l.to} className="sc-quick-link sc-panel">
                <div className="fs-3" aria-hidden="true">{l.icon}</div>
                <div className="fw-semibold">{l.title}</div>
                <div className="small text-muted">{l.text}</div>
              </Link>
            </div>
          ))}
        </div>
      </section>

      <section className="container pb-4" aria-label="Categories">
        <h2 className="h4 mb-3">Shop by category</h2>
        {products.loading && <LoadingSpinner label="Loading products..." />}
        {!products.loading && products.error && <ErrorMessage message={products.error.message} onRetry={products.reload} />}
        {!products.loading && !products.error && list.length === 0 && (
          <EmptyState icon="🛒" title="No products available" message="Check back soon — products are being added." />
        )}
        {categories.length > 0 && (
          <div className="d-flex flex-wrap gap-2">
            {categories.map(([name, count]) => (
              <Link key={name} to={`/compare?category=${encodeURIComponent(name)}`} className="btn btn-outline-forest btn-sm">
                {name} ({count})
              </Link>
            ))}
          </div>
        )}
      </section>

      {featured.products.length > 0 && (
        <section className="container pb-4" aria-label="Featured products">
          <h2 className="h4 mb-1">Biggest price gaps</h2>
          <p className="text-muted small">Products where choosing the right platform saves the most.</p>
          <ProductGrid products={featured.products} pricingById={featured.pricingById} />
        </section>
      )}

      <section className="container pb-4" aria-label="Deals">
        <h2 className="h4 mb-3">Deals</h2>
        <div className="row g-3">
          <div className="col-md-6">
            <div className="sc-panel h-100">
              <h3 className="h6">Recent price drops</h3>
              {drops.loading && <p className="text-muted small mb-0">Loading...</p>}
              {drops.error && (drops.error.code === 'MOCK_UNSUPPORTED' ? <p className="text-muted small mb-0">{drops.error.message}</p> : <ErrorMessage message={drops.error.message} onRetry={drops.reload} />)}
              {drops.data && topDrops.length === 0 && <p className="text-muted small mb-0">No price drops recorded yet.</p>}
              <ul className="list-unstyled small mb-0">
                {topDrops.map((d) => (
                  <li key={`${d.product_id}-${d.platform_id}`} className="py-1 border-top">
                    <Link to={`/compare/${d.product_id}`}>{nameById[d.product_id] || `Product ${d.product_id}`}</Link>: {formatPrice(d.previous_price)} → {formatPrice(d.current_price)} ({d.drop_percent}%){' '}
                    <PriceStatusBadge status={entryStatus({ available: true, price: d.current_price }, { data_source: d.source, last_updated: d.recorded_at })} />
                  </li>
                ))}
              </ul>
            </div>
          </div>
          <div className="col-md-6">
            <div className="sc-panel h-100">
              <h3 className="h6">Offers in the data</h3>
              {offers.length === 0 ? <p className="text-muted small mb-0">No offers are listed right now.</p> : (
                <ul className="list-unstyled small mb-0">
                  {offers.map((o, i) => (
                    <li key={i} className="py-1 border-top">
                      <Link to={`/compare/${o.product.id}`}>{o.product.name}</Link> on {o.platform}: {o.offer.title}
                      {o.offer.discount_amount != null ? ` (${formatPrice(o.offer.discount_amount)} off)` : ''}{' '}
                      <PriceStatusBadge status={entryStatus({ available: true, price: o.price }, o.meta)} />
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      </section>

      <section className="container pb-4" aria-label="Platform coverage and source status">
        <h2 className="h4 mb-3">Platform coverage &amp; sources{list.length > 0 ? ` · ${pluralize(list.length, 'product')} tracked` : ''}</h2>
        <div className="sc-panel"><SourceStatusPanel /></div>
      </section>

      <section className="container pb-5">
        <div className="row g-3">
          {FEATURES.map((feature) => (
            <div className="col-md-4" key={feature.title}><FeatureCard {...feature} /></div>
          ))}
        </div>
      </section>

      <HowItWorks />
    </div>
  )
}

export default HomePage
