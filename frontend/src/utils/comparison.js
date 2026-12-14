import { entrySource, entryStatus, entryUpdatedAt } from './priceStatus'

/**
 * Reduces one GET /compare response to what a product card / list row needs.
 * Prices, best platform and saving come straight from the backend summary; nothing is recomputed.
 * With a platformId, that platform's own price is used instead of the overall lowest.
 */
export function summarizeComparison(data, platformId, now = Date.now()) {
  if (!data) return null
  const prices = Array.isArray(data.prices) ? data.prices : []
  const summary = data.summary || {}
  const meta = data.meta || {}
  const available = prices.filter((p) => p.available && p.price != null)

  let entry
  if (platformId) {
    entry = prices.find((p) => p.platform_id === Number(platformId))
  } else {
    entry = available.find((p) => p.platform === summary.best_platform)
  }
  const usable = entry && entry.available && entry.price != null
  const offers = available.map((p) => (p.offer && p.offer.discount_amount != null ? Number(p.offer.discount_amount) : 0))

  return {
    price: usable ? entry.price : null,
    platform: usable ? entry.platform : null,
    status: entryStatus(usable ? entry : { available: false }, meta, now),
    source: usable ? entrySource(entry, meta) : null,
    updatedAt: usable ? entryUpdatedAt(entry, meta) : null,
    saving: platformId ? null : summary.potential_saving ?? null,
    availableCount: available.length,
    offerDiscount: offers.length ? Math.max(...offers) : 0
  }
}

export const SORTS = {
  name: 'Name (A–Z)',
  price: 'Lowest price',
  discount: 'Biggest offer',
  availability: 'Most available'
}

/** rows: [{ product, pricing }] -> sorted copy. Unpriced products always sort last for price/discount. */
export function sortRows(rows, sort) {
  const byName = (a, b) => a.product.name.localeCompare(b.product.name)
  const out = [...rows]
  const priced = (r) => r.pricing && r.pricing.price != null
  if (sort === 'price') {
    out.sort((a, b) => (priced(a) !== priced(b) ? (priced(a) ? -1 : 1) : priced(a) ? a.pricing.price - b.pricing.price || byName(a, b) : byName(a, b)))
  } else if (sort === 'discount') {
    out.sort((a, b) => (b.pricing ? b.pricing.offerDiscount : 0) - (a.pricing ? a.pricing.offerDiscount : 0) || byName(a, b))
  } else if (sort === 'availability') {
    out.sort((a, b) => (b.pricing ? b.pricing.availableCount : 0) - (a.pricing ? a.pricing.availableCount : 0) || byName(a, b))
  } else {
    out.sort(byName)
  }
  return out
}
