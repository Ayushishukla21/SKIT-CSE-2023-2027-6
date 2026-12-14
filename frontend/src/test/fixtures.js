export const product = (id = 1, over = {}) => ({ id, name: `Product ${id}`, brand: 'Brand', category: 'Dairy', quantity: 1, unit: 'L', image_url: null, ...over })

/** A GET /compare response: Zepto cheapest (62), Instamart unavailable. */
export const compareFixture = (over = {}) => ({
  product: product(1, { name: 'Milk' }),
  prices: [
    { platform_id: 1, platform: 'Blinkit', price: 68, currency: 'INR', available: true, offer: null },
    { platform_id: 2, platform: 'Zepto', price: 62, currency: 'INR', available: true, offer: { title: 'Save', discount_amount: 2 } },
    { platform_id: 3, platform: 'Instamart', price: null, currency: 'INR', available: false, offer: null }
  ],
  summary: { lowest_price: 62, highest_price: 68, potential_saving: 6, best_platform: 'Zepto' },
  meta: { data_source: 'demo', last_updated: '2026-10-01T10:00:00Z' },
  ...over
})

export const planFixture = (over = {}) => ({
  platforms: [
    { platform_id: 2, platform: 'Zepto', total: 124, items_found: 1, complete: true },
    { platform_id: 1, platform: 'Blinkit', total: 136, items_found: 1, complete: true }
  ],
  cheapest_single_platform: { platform_id: 2, platform: 'Zepto', total: 124, items_found: 1, complete: true },
  split_basket: { items: [{ product_id: 1, name: 'Milk', count: 2, platform_id: 2, platform: 'Zepto', unit_price: 62, line_total: 124 }], total: 124, unavailable_product_ids: [] },
  meta: { data_source: 'demo' },
  ...over
})

export const apiError = (code, message = 'Something failed') => Object.assign(new Error(message), { code, message })
