import { useEffect, useMemo, useRef, useState, useCallback } from 'react'
import { useSearchParams } from 'react-router-dom'
import SearchBar from '../components/SearchBar'
import ProductGrid from '../components/ProductGrid'
import ProductFilters from '../components/ProductFilters'
import LoadingSpinner from '../components/LoadingSpinner'
import ErrorMessage from '../components/ErrorMessage'
import EmptyState from '../components/EmptyState'
import { getProducts, searchProducts } from '../services/api'
import { useComparisons } from '../hooks/useComparisons'
import { summarizeComparison, sortRows, SORTS } from '../utils/comparison'
import { platformById } from '../utils/platforms'
import { pluralize } from '../utils/format'

/**
 * Search + filter + sort. Filters live in the URL (?q=&category=&platform=&sort=) so links from the
 * dashboard work and the browser Back button restores the view. Prices come from /compare per product
 * (cached), so changing filters or sort never refetches.
 */
function ComparePage() {
  const [params, setParams] = useSearchParams()
  const query = params.get('q') || ''
  const category = params.get('category') || ''
  const platformId = params.get('platform') || ''
  const sort = SORTS[params.get('sort')] ? params.get('sort') : 'name'

  const [products, setProducts] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const requestId = useRef(0) // ignore stale responses when requests overlap

  const setParam = useCallback(
    (key, value) =>
      setParams((prev) => {
        const next = new URLSearchParams(prev)
        if (value) next.set(key, value)
        else next.delete(key)
        return next
      }),
    [setParams]
  )

  const load = useCallback(async () => {
    const id = ++requestId.current
    setLoading(true)
    setError(null)
    try {
      const data = query ? await searchProducts(query, 50) : await getProducts({ page: 1, per_page: 50 })
      if (id !== requestId.current) return
      setProducts(Array.isArray(data.products) ? data.products : [])
    } catch (err) {
      if (id !== requestId.current) return
      setError(err)
    } finally {
      if (id === requestId.current) setLoading(false)
    }
  }, [query])

  useEffect(() => {
    load()
  }, [load])

  const categories = useMemo(() => [...new Set(products.map((p) => p.category).filter(Boolean))].sort(), [products])
  const inCategory = useMemo(() => (category ? products.filter((p) => p.category === category) : products), [products, category])

  const ids = useMemo(() => inCategory.map((p) => p.id), [inCategory])
  const comparisons = useComparisons(ids)

  const rows = useMemo(
    () =>
      inCategory.map((product) => {
        const data = comparisons.byId[product.id]
        const failed = comparisons.errors[product.id]
        const pricing = data
          ? summarizeComparison(data, platformId)
          : { loading: !failed && comparisons.loading, error: Boolean(failed), price: null }
        return { product, pricing }
      }),
    [inCategory, comparisons.byId, comparisons.errors, comparisons.loading, platformId]
  )

  // Platform filter: keep products that actually have a price on that platform (once known).
  const filtered = useMemo(
    () => (platformId ? rows.filter((r) => r.pricing.loading || r.pricing.error || r.pricing.price != null) : rows),
    [rows, platformId]
  )
  const sorted = useMemo(() => sortRows(filtered, sort), [filtered, sort])
  const pricingById = useMemo(() => Object.fromEntries(sorted.map((r) => [r.product.id, r.pricing])), [sorted])
  const visible = sorted.map((r) => r.product)

  const platformName = platformId ? (platformById(platformId) || {}).name : ''
  const hasFilters = Boolean(category || platformId)

  return (
    <div>
      <section className="sc-hero py-4">
        <div className="container">
          <h1 className="h3">Compare Grocery Prices</h1>
          <p className="mb-0">Pick a product below to see its price on every platform, side by side.</p>
        </div>
      </section>

      <SearchBar
        key={query}
        onSearch={(q) => setParam('q', q)}
        onClear={() => setParam('q', '')}
        isSearching={Boolean(query)}
        query={query}
      />

      <section className="container py-5">
        {loading && <LoadingSpinner label={query ? 'Searching...' : 'Loading products...'} />}

        {!loading && error && <ErrorMessage message={error.message} onRetry={load} />}

        {!loading && !error && products.length === 0 && (
          <EmptyState
            icon={query ? '🔍' : '🛒'}
            title={query ? 'No products found' : 'No products available'}
            message={query ? `We couldn't find anything matching "${query}".` : 'Check back soon — products are being added.'}
          />
        )}

        {!loading && !error && products.length > 0 && (
          <>
            <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
              <p className="text-muted small mb-0" role="status">
                {query ? `${pluralize(visible.length, 'result')} for "${query}"` : pluralize(visible.length, 'product')}
                {category ? ` in ${category}` : ''}
                {platformName ? ` on ${platformName}` : ''}
              </p>
              <ProductFilters
                categories={categories}
                category={category}
                onCategory={(c) => setParam('category', c)}
                platformId={platformId}
                onPlatform={(p) => setParam('platform', p)}
                sort={sort}
                onSort={(s) => setParam('sort', s === 'name' ? '' : s)}
              />
            </div>

            {comparisons.loading === false && Object.keys(comparisons.errors).length > 0 && (
              <ErrorMessage
                message={`Prices could not be loaded for ${pluralize(Object.keys(comparisons.errors).length, 'product')}.`}
                onRetry={comparisons.reload}
              />
            )}

            {visible.length === 0 ? (
              <EmptyState
                icon="🧺"
                title="Nothing matches these filters"
                message={hasFilters ? `No product is priced${platformName ? ` on ${platformName}` : ''}${category ? ` in ${category}` : ''}.` : ''}
                actionLabel={hasFilters ? 'Clear filters' : undefined}
                actionTo={hasFilters ? `/compare${query ? `?q=${encodeURIComponent(query)}` : ''}` : undefined}
              />
            ) : (
              <ProductGrid products={visible} pricingById={pricingById} />
            )}
          </>
        )}
      </section>
    </div>
  )
}

export default ComparePage
