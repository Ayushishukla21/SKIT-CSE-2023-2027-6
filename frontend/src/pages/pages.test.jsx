import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Routes, Route, useLocation } from 'react-router-dom'
import ComparePage from './ComparePage'
import ComparisonPage from './ComparisonPage'
import HomePage from './HomePage'
import BudgetPage from './BudgetPage'
import AlertsPage from './AlertsPage'
import AssistantPage from './AssistantPage'
import RecommendationsPage from './RecommendationsPage'
import App from '../App'
import * as api from '../services/api'
import { clearComparisonCache } from '../hooks/useComparisons'
import { compareFixture, planFixture, product, apiError } from '../test/fixtures'

vi.mock('../services/api', () => ({
  isMockMode: false,
  getProducts: vi.fn(), searchProducts: vi.fn(), compareProduct: vi.fn(), getProductHistory: vi.fn(), getProductPrediction: vi.fn(),
  getRecommendations: vi.fn(), planBasket: vi.fn(), getPriceDrops: vi.fn(), getCollectionStatus: vi.fn(), askAssistant: vi.fn()
}))

const PRODUCTS = [product(1, { name: 'Milk', category: 'Dairy' }), product(2, { name: 'Atta', category: 'Staples', quantity: 5, unit: 'kg' }), product(3, { name: 'Tea', category: 'Beverages' })]
const cmp = (id, lowest, best = 'Zepto', over = {}) => compareFixture({ product: PRODUCTS[id - 1], summary: { lowest_price: lowest, highest_price: lowest + 5, potential_saving: 5, best_platform: best }, prices: [{ platform_id: 2, platform: best, price: lowest, available: true, offer: null }, { platform_id: 1, platform: 'Blinkit', price: lowest + 5, available: true, offer: null }], ...over })
const STATUS = { pincode: null, platforms: [1, 2, 3, 4].map((id) => ({ platform_id: id, platform: ['Blinkit', 'Zepto', 'Instamart', 'Flipkart Minutes'][id - 1], access_configured: false, last_run: null })) }

const Where = () => <p data-testid="where">{useLocation().pathname + useLocation().search}</p>
const at = (ui, path = '/') => render(<MemoryRouter initialEntries={[path]}>{ui}<Where /></MemoryRouter>)

beforeEach(() => {
  vi.resetAllMocks()
  clearComparisonCache()
  localStorage.clear()
  api.getProducts.mockResolvedValue({ products: PRODUCTS, pagination: { total: 3 } })
  api.compareProduct.mockImplementation((id) => Promise.resolve([null, cmp(1, 62), cmp(2, 259), cmp(3, 142)][id]))
  api.getPriceDrops.mockResolvedValue({ min_percent: 5, alerts: [] })
  api.getCollectionStatus.mockResolvedValue(STATUS)
  api.getProductHistory.mockResolvedValue({ history: [] })
  api.getProductPrediction.mockRejectedValue(apiError('PREDICTION_UNAVAILABLE'))
})

const cardNames = () => screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)

describe('ComparePage filters and sorting', () => {
  it('shows a status badge and price on every card', async () => {
    at(<ComparePage />, '/compare')
    await screen.findByText('₹62.00')
    expect(await screen.findAllByTestId('price-status')).toHaveLength(3)
    expect(screen.getAllByTestId('price-status')[0]).toHaveTextContent('DEMO')
  })
  it('sorts by lowest price without refetching prices', async () => {
    at(<ComparePage />, '/compare')
    await screen.findByText('₹259.00')
    expect(cardNames()).toEqual(['Atta', 'Milk', 'Tea']) // name order
    const calls = api.compareProduct.mock.calls.length
    await userEvent.selectOptions(screen.getByLabelText('Sort products'), 'price')
    expect(cardNames()).toEqual(['Milk', 'Tea', 'Atta'])
    expect(api.compareProduct).toHaveBeenCalledTimes(calls)
  })
  it('platform filter keeps only products priced on that platform', async () => {
    api.compareProduct.mockImplementation((id) => Promise.resolve(id === 2 ? cmp(2, 259, 'Zepto', { prices: [{ platform_id: 2, platform: 'Zepto', price: 259, available: true, offer: null }] }) : cmp(id, 62)))
    at(<ComparePage />, '/compare')
    await screen.findByText('₹259.00')
    await userEvent.selectOptions(screen.getByLabelText('Filter by platform'), '1')
    await waitFor(() => expect(screen.queryByText('Atta')).not.toBeInTheDocument())
    expect(screen.getByRole('status')).toHaveTextContent('2 products on Blinkit')
  })
  it('combines category and platform filters, and offers a way out when nothing matches', async () => {
    at(<ComparePage />, '/compare?category=Dairy&platform=3')
    expect(await screen.findByText('Nothing matches these filters')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Clear filters' })).toHaveAttribute('href', '/compare')
  })
  it('reads the search term from the URL', async () => {
    api.searchProducts.mockResolvedValue({ products: [PRODUCTS[0]], count: 1 })
    at(<ComparePage />, '/compare?q=milk')
    expect(await screen.findByText('1 result for "milk"')).toBeInTheDocument()
    expect(api.searchProducts).toHaveBeenCalledWith('milk', 50)
  })
  it('reports products whose price failed to load instead of guessing', async () => {
    api.compareProduct.mockImplementation((id) => (id === 3 ? Promise.reject(apiError('DATABASE_ERROR')) : Promise.resolve(cmp(id, 62))))
    at(<ComparePage />, '/compare')
    expect(await screen.findByText('Prices could not be loaded for 1 product.')).toBeInTheDocument()
    expect(screen.getByText('Price unavailable right now')).toBeInTheDocument()
  })
})

describe('ComparisonPage (product details)', () => {
  const renderDetail = (id = 1) => render(<MemoryRouter initialEntries={[`/compare/${id}`]}><Routes><Route path="/compare/:productId" element={<ComparisonPage />} /></Routes></MemoryRouter>)
  beforeEach(() => {
    api.getRecommendations.mockResolvedValue({ product: PRODUCTS[0], best_platform: 'Zepto', lowest_price: 62, recorded_low: 60, at_recorded_low: false, alternatives: [], meta: { data_source: 'demo' } })
  })

  it('shows per-platform status, insights, recommendation and the prediction-unavailable state', async () => {
    api.compareProduct.mockResolvedValue(compareFixture())
    renderDetail()
    expect(await screen.findByText('Price insights')).toBeInTheDocument()
    expect(screen.getAllByTestId('price-status').map((b) => b.textContent)).toEqual(expect.arrayContaining(['DEMO', 'UNAVAILABLE']))
    expect(await screen.findByText(/Zepto currently has the lowest price/)).toBeInTheDocument()
    expect((await screen.findAllByText(/not available yet|unavailable/i)).length).toBeGreaterThan(0)
  })
  it('shows not-found for an unknown product', async () => {
    api.compareProduct.mockRejectedValue(apiError('PRODUCT_NOT_FOUND'))
    renderDetail(999)
    expect(await screen.findByText('Product not found')).toBeInTheDocument()
  })
  it('shows an error with retry for other failures', async () => {
    api.compareProduct.mockRejectedValueOnce(apiError('NETWORK_ERROR', 'Unable to reach the server.')).mockResolvedValueOnce(compareFixture())
    renderDetail()
    await userEvent.click(await screen.findByRole('button', { name: /try again/i }))
    expect(await screen.findByText('Price insights')).toBeInTheDocument()
  })
  it('keeps the page usable when the recommendation endpoint fails', async () => {
    api.compareProduct.mockResolvedValue(compareFixture())
    api.getRecommendations.mockRejectedValue(apiError('DATABASE_ERROR', 'db down'))
    renderDetail()
    expect(await screen.findByText(/Recommendation unavailable: db down/)).toBeInTheDocument()
    expect(screen.getByText('₹62.00', { selector: 'p' })).toBeInTheDocument()
  })
})

describe('HomePage', () => {
  it('builds the dashboard from API data only', async () => {
    api.getPriceDrops.mockResolvedValue({ alerts: [{ product_id: 1, platform_id: 2, previous_price: 70, current_price: 62, drop_percent: 11.43, source: 'demo', recorded_at: '2026-10-08T10:00:00Z' }] })
    at(<HomePage />)
    expect(await screen.findByRole('link', { name: 'Dairy (1)' })).toHaveAttribute('href', '/compare?category=Dairy')
    expect(await screen.findByText('Biggest price gaps')).toBeInTheDocument()
    expect(await screen.findByText(/11.43%/)).toBeInTheDocument()
    expect(await screen.findByText(/No live price feed is connected/)).toBeInTheDocument()
    expect(screen.getByText('No offers are listed right now.')).toBeInTheDocument()
  })
  it('search sends the user to the compare page', async () => {
    at(<HomePage />)
    await userEvent.type(screen.getByLabelText('Search products'), 'milk powder')
    await userEvent.click(screen.getByRole('button', { name: 'Search' }))
    expect(screen.getByTestId('where')).toHaveTextContent('/compare?q=milk%20powder')
  })
  it('shows errors with retry instead of fake products', async () => {
    api.getProducts.mockRejectedValueOnce(apiError('NETWORK_ERROR', 'Unable to reach the server.')).mockResolvedValue({ products: PRODUCTS })
    at(<HomePage />)
    expect(await screen.findByText('Unable to reach the server.')).toBeInTheDocument()
    await userEvent.click(screen.getAllByRole('button', { name: /try again/i })[0])
    expect(await screen.findByRole('link', { name: 'Dairy (1)' })).toBeInTheDocument()
  })
  it('reports a failed source-status call without breaking the page', async () => {
    api.getCollectionStatus.mockRejectedValue(apiError('DATABASE_ERROR', 'db'))
    at(<HomePage />)
    expect(await screen.findByText(/Source status unavailable: db/)).toBeInTheDocument()
    expect(screen.getByText('Shop by category')).toBeInTheDocument()
  })
})

describe('BudgetPage', () => {
  const addProduct = async (name) => {
    await screen.findByRole('option', { name: new RegExp(name) })
    await userEvent.selectOptions(screen.getByLabelText('Product to add'), screen.getByRole('option', { name: new RegExp(name) }))
    await userEvent.click(screen.getByRole('button', { name: 'Add' }))
  }
  it('starts empty, adds a product, requests the plan and shows the totals', async () => {
    api.planBasket.mockResolvedValue(planFixture())
    at(<BudgetPage />)
    expect(await screen.findByText('Your basket is empty')).toBeInTheDocument()
    await addProduct('Milk')
    await waitFor(() => expect(api.planBasket).toHaveBeenCalledWith([{ productId: 1, quantity: 1 }], undefined), { timeout: 2000 })
    expect(await screen.findByTestId('budget-summary')).toBeInTheDocument()
  })
  it('quantity change and budget are sent to the backend (debounced)', async () => {
    api.planBasket.mockResolvedValue(planFixture({ budget: { amount: 500, single_platform: { within_budget: true, remaining: 376 }, split_basket: { within_budget: true, remaining: 376 } } }))
    at(<BudgetPage />)
    await addProduct('Milk')
    const qty = await screen.findByLabelText('Quantity for Milk')
    await userEvent.clear(qty); await userEvent.type(qty, '3')
    await userEvent.type(screen.getByLabelText('Budget (₹)'), '500')
    await waitFor(() => expect(api.planBasket).toHaveBeenLastCalledWith([{ productId: 1, quantity: 3 }], 500), { timeout: 2500 })
    expect(await screen.findAllByText(/within budget, ₹376.00 remaining/)).toHaveLength(2)
  })
  it('rejects an invalid budget and does not call the API', async () => {
    api.planBasket.mockResolvedValue(planFixture())
    at(<BudgetPage />)
    await addProduct('Milk')
    await waitFor(() => expect(api.planBasket).toHaveBeenCalled(), { timeout: 2000 })
    api.planBasket.mockClear()
    await userEvent.type(screen.getByLabelText('Budget (₹)'), '-5')
    expect(await screen.findByText('Budget must be a positive number.')).toBeInTheDocument()
    await new Promise((r) => setTimeout(r, 600))
    expect(api.planBasket).not.toHaveBeenCalled()
  })
  it('removes items and clears the basket', async () => {
    api.planBasket.mockResolvedValue(planFixture())
    at(<BudgetPage />)
    await addProduct('Milk'); await addProduct('Atta')
    await userEvent.click(await screen.findByRole('button', { name: 'Remove Milk' }))
    expect(screen.queryByLabelText('Quantity for Milk')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Clear basket' }))
    expect(await screen.findByText('Your basket is empty')).toBeInTheDocument()
  })
  it('restores a saved basket and shows backend errors with retry', async () => {
    localStorage.setItem('sc.basket', JSON.stringify([{ productId: 2, quantity: 4 }]))
    api.planBasket.mockRejectedValueOnce(apiError('DATABASE_ERROR', 'db down')).mockResolvedValueOnce(planFixture())
    at(<BudgetPage />)
    expect(await screen.findByLabelText('Quantity for Atta')).toHaveValue(4)
    expect(await screen.findByText(/Could not calculate the basket: db down/, {}, { timeout: 2000 })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /try again/i }))
    expect(await screen.findByTestId('budget-summary')).toBeInTheDocument()
  })
  it('ignores a corrupt saved basket', async () => {
    localStorage.setItem('sc.basket', '{broken')
    at(<BudgetPage />)
    expect(await screen.findByText('Your basket is empty')).toBeInTheDocument()
  })
})

describe('AlertsPage', () => {
  const create = async (productName, target) => {
    await screen.findByRole('option', { name: new RegExp(productName) })
    await userEvent.selectOptions(screen.getByLabelText('Product'), screen.getByRole('option', { name: new RegExp(productName) }))
    await userEvent.clear(screen.getByLabelText(/Alert me at or below/))
    await userEvent.type(screen.getByLabelText(/Alert me at or below/), String(target))
    await userEvent.click(screen.getByRole('button', { name: 'Create alert' }))
  }
  it('flags a reached target, records it in history, and keeps a far target as Watching', async () => {
    at(<AlertsPage />)
    expect(await screen.findByText('No alerts yet. Create one to watch a price.')).toBeInTheDocument()
    await create('Milk', 70)
    expect(await screen.findByText('Target reached')).toBeInTheDocument()
    expect(await screen.findAllByText(/Milk: ₹62.00 on Zepto \(target ₹70.00\)/)).toHaveLength(1) // logged once, not twice
    await create('Atta', 1)
    expect(await screen.findByText('Watching')).toBeInTheDocument()
    expect(JSON.parse(localStorage.getItem('sc.alerts'))).toHaveLength(2)
  })
  it('validates and rejects duplicates', async () => {
    at(<AlertsPage />)
    await screen.findByRole('option', { name: /Milk/ })
    await userEvent.click(screen.getByRole('button', { name: 'Create alert' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Choose a product')
    await create('Milk', 10)
    await create('Milk', 10)
    expect(screen.getByRole('alert')).toHaveTextContent('already have this alert')
  })
  it('deletes an alert', async () => {
    at(<AlertsPage />)
    await create('Milk', 10)
    await userEvent.click(await screen.findByRole('button', { name: 'Delete alert for Milk' }))
    expect(await screen.findByText('No alerts yet. Create one to watch a price.')).toBeInTheDocument()
  })
  it('shows an alert as "No price available" when nothing is on sale', async () => {
    api.compareProduct.mockResolvedValue(compareFixture({ prices: [{ platform_id: 1, platform: 'Blinkit', price: null, available: false, offer: null }], summary: { lowest_price: null, highest_price: null, potential_saving: null, best_platform: null } }))
    at(<AlertsPage />)
    await create('Milk', 100)
    expect(await screen.findByText('No price available')).toBeInTheDocument()
  })
  it('lists backend price drops and handles that endpoint failing', async () => {
    api.getPriceDrops.mockResolvedValue({ alerts: [{ product_id: 2, platform_id: 1, previous_price: 285, current_price: 270, drop_percent: 5.26, source: 'demo', recorded_at: '2026-10-09T10:00:00Z' }] })
    const { unmount } = at(<AlertsPage />)
    expect(await screen.findByText(/5.26%/)).toBeInTheDocument()
    unmount()
    api.getPriceDrops.mockRejectedValue(apiError('DATABASE_ERROR', 'db'))
    at(<AlertsPage />)
    expect(await screen.findByText(/Price-drop notifications unavailable: db/)).toBeInTheDocument()
  })
  it('changing the minimum drop refetches with that percentage', async () => {
    at(<AlertsPage />)
    await screen.findByLabelText('Show price drops of at least')
    await userEvent.selectOptions(screen.getByLabelText('Show price drops of at least'), '10')
    await waitFor(() => expect(api.getPriceDrops).toHaveBeenLastCalledWith({ minPercent: 10 }))
  })
})

describe('AssistantPage', () => {
  it('shows the backend error and never invents a reply', async () => {
    api.askAssistant.mockRejectedValue(apiError('CHATBOT_UNAVAILABLE', 'The shopping assistant backend is not connected yet.'))
    at(<AssistantPage />)
    await userEvent.type(screen.getByLabelText('Message'), 'cheapest milk?')
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText('cheapest milk?')).toBeInTheDocument()
    expect(await screen.findByText(/not connected yet/)).toBeInTheDocument()
    expect(within(screen.getByRole('log')).getAllByText(/./).length).toBeGreaterThan(0)
  })
  it('retries the failed message, and shows a reply when the backend gives one', async () => {
    api.askAssistant.mockRejectedValueOnce(apiError('X', 'down')).mockResolvedValueOnce({ reply: 'Zepto is cheapest.' })
    at(<AssistantPage />)
    await userEvent.type(screen.getByLabelText('Message'), 'hi')
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Zepto is cheapest.')).toBeInTheDocument()
    expect(api.askAssistant).toHaveBeenCalledTimes(2)
    expect(screen.queryByText('down')).not.toBeInTheDocument()
  })
  it('does not send blank messages', async () => {
    at(<AssistantPage />)
    expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled()
    await userEvent.type(screen.getByLabelText('Message'), '   ')
    expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled()
  })
})

describe('RecommendationsPage', () => {
  it('loads a recommendation for the chosen product (and keeps it in the URL)', async () => {
    api.getRecommendations.mockResolvedValue({ product: PRODUCTS[0], best_platform: 'Zepto', lowest_price: 62, recorded_low: null, at_recorded_low: null, alternatives: [], meta: { data_source: 'demo' } })
    at(<RecommendationsPage />, '/recommendations')
    await screen.findByRole('option', { name: /Milk/ })
    await userEvent.selectOptions(screen.getByLabelText('Product'), '1')
    expect(await screen.findByTestId('recommendation-card')).toBeInTheDocument()
    expect(api.getRecommendations).toHaveBeenCalledWith('1')
    expect(screen.getByTestId('where')).toHaveTextContent('?product=1')
  })
  it('shows error + retry, and not-found for a bad product id', async () => {
    api.getRecommendations.mockRejectedValueOnce(apiError('DATABASE_ERROR', 'db')).mockRejectedValueOnce(apiError('PRODUCT_NOT_FOUND'))
    at(<RecommendationsPage />, '/recommendations?product=1')
    await userEvent.click(await screen.findByRole('button', { name: /try again/i }))
    expect(await screen.findByText('Product not found')).toBeInTheDocument()
  })
})

describe('App navigation', () => {
  it.each([
    ['/', /Stop overpaying/],
    ['/compare', 'Compare Grocery Prices'],
    ['/recommendations', 'Smart Recommendations'],
    ['/budget', 'Budget Planner'],
    ['/alerts', /Deal & Alert Centre/],
    ['/assistant', 'Shopping Assistant'],
    ['/nope', /not found|404/i]
  ])('route %s renders', async (path, heading) => {
    render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>)
    expect(await screen.findByRole('heading', { name: heading, level: path === '/nope' ? undefined : 1 })).toBeInTheDocument()
  })
  it('navbar links change the page', async () => {
    render(<MemoryRouter><App /></MemoryRouter>)
    await userEvent.click(screen.getByRole('link', { name: 'Budget Planner' }))
    expect(await screen.findByRole('heading', { name: 'Budget Planner', level: 1 })).toBeInTheDocument()
  })
})
