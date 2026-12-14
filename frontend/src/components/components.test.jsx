import { describe, it, expect, vi } from 'vitest'
import { render, screen, within, fireEvent } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import PriceStatusBadge from './PriceStatusBadge'
import PlatformPriceCard from './PlatformPriceCard'
import PriceTrendChart from './PriceTrendChart'
import ProductCard from './ProductCard'
import ProductFilters from './ProductFilters'
import RecommendationCard, { buildReasons } from './RecommendationCard'
import BudgetSummary, { basketSavings } from './BudgetSummary'
import BasketItem from './BasketItem'
import AlertForm, { validateAlert } from './AlertForm'
import NotificationPanel from './NotificationPanel'
import Navbar from './Navbar'
import { product, planFixture } from '../test/fixtures'

const wrap = (ui) => render(<MemoryRouter>{ui}</MemoryRouter>)

describe('PriceStatusBadge', () => {
  it.each(['LIVE', 'DEMO', 'STALE', 'UNAVAILABLE'])('renders the %s text (not colour alone)', (s) => {
    render(<PriceStatusBadge status={s} />)
    expect(screen.getByTestId('price-status')).toHaveTextContent(s)
  })
  it('shows source and time when asked, and explains itself in the tooltip', () => {
    render(<PriceStatusBadge status="LIVE" source="authorized" updatedAt="2026-12-13T06:00:00Z" showDetails />)
    expect(screen.getByText('Authorized feed')).toBeInTheDocument()
    expect(screen.getByTestId('price-status').title).toMatch(/Source: Authorized feed/)
  })
})

describe('PlatformPriceCard', () => {
  const meta = { data_source: 'demo', last_updated: '2026-10-01T10:00:00Z' }
  it('labels a demo price DEMO with its source and last updated time', () => {
    render(<PlatformPriceCard entry={{ platform: 'Zepto', price: 62, available: true }} meta={meta} isBest />)
    expect(screen.getByText('₹62.00')).toBeInTheDocument()
    expect(screen.getByTestId('price-status')).toHaveTextContent('DEMO')
    expect(screen.getByText('Demo data')).toBeInTheDocument()
    expect(screen.getByText('Best Price')).toBeInTheDocument()
  })
  it('never shows a price or LIVE for an unavailable platform', () => {
    render(<PlatformPriceCard entry={{ platform: 'Instamart', price: null, available: false }} meta={{ data_source: 'authorized', last_updated: new Date().toISOString() }} />)
    expect(screen.getByTestId('price-status')).toHaveTextContent('UNAVAILABLE')
    expect(screen.getByText('Unavailable')).toBeInTheDocument()
  })
  it('only shows an offer that exists in the data', () => {
    render(<PlatformPriceCard entry={{ platform: 'Zepto', price: 62, available: true, offer: null }} meta={meta} />)
    expect(screen.queryByText(/off/)).not.toBeInTheDocument()
  })
})

describe('PriceTrendChart', () => {
  it('explains when there are too few points', () => {
    render(<PriceTrendChart rows={[{ platform_id: 1, price: 5, available: true, recorded_at: '2026-10-01T10:00:00Z' }]} />)
    expect(screen.getByRole('status')).toHaveTextContent(/Not enough priced observations/)
  })
  it('draws one line per platform and leaves a gap for unavailable rows', () => {
    const rows = [
      { platform_id: 1, price: 10, available: true, recorded_at: '2026-10-01T10:00:00Z' },
      { platform_id: 1, price: 12, available: true, recorded_at: '2026-10-02T10:00:00Z' },
      { platform_id: 1, price: null, available: false, recorded_at: '2026-10-03T10:00:00Z' },
      { platform_id: 1, price: 11, available: true, recorded_at: '2026-10-04T10:00:00Z' },
      { platform_id: 2, price: 9, available: true, recorded_at: '2026-10-01T10:00:00Z' },
      { platform_id: 2, price: 8, available: true, recorded_at: '2026-10-02T10:00:00Z' }
    ]
    const { container } = render(<PriceTrendChart rows={rows} />)
    expect(container.querySelectorAll('polyline')).toHaveLength(2) // Blinkit 1st segment + Zepto; the lone point after the gap is a dot
    expect(container.querySelectorAll('circle')).toHaveLength(5)
    expect(screen.getByText('Blinkit')).toBeInTheDocument()
  })
})

describe('ProductCard', () => {
  it('is the plain card without pricing', () => {
    wrap(<ProductCard product={product(1, { name: 'Milk' })} />)
    expect(screen.queryByTestId('price-status')).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Compare Prices' })).toHaveAttribute('href', '/compare/1')
  })
  it('shows price, platform, status and saving', () => {
    wrap(<ProductCard product={product(1)} pricing={{ price: 62, platform: 'Zepto', status: 'DEMO', source: 'demo', saving: 6 }} />)
    expect(screen.getByText('₹62.00')).toBeInTheDocument()
    expect(screen.getByText('lowest on Zepto')).toBeInTheDocument()
    expect(screen.getByText('Save up to ₹6.00')).toBeInTheDocument()
  })
  it('handles loading, failed and unpriced states honestly', () => {
    const { rerender } = wrap(<ProductCard product={product(1)} pricing={{ loading: true }} />)
    expect(screen.getByText('Loading price...')).toBeInTheDocument()
    rerender(<MemoryRouter><ProductCard product={product(1)} pricing={{ error: true }} /></MemoryRouter>)
    expect(screen.getByText('Price unavailable right now')).toBeInTheDocument()
    rerender(<MemoryRouter><ProductCard product={product(1)} pricing={{ price: null }} /></MemoryRouter>)
    expect(screen.getByTestId('price-status')).toHaveTextContent('UNAVAILABLE')
  })
})

describe('ProductFilters', () => {
  it('reports category, platform and sort changes', async () => {
    const h = { onCategory: vi.fn(), onPlatform: vi.fn(), onSort: vi.fn() }
    render(<ProductFilters categories={['Dairy', 'Snacks']} category="" platformId="" sort="name" {...h} />)
    await userEvent.click(screen.getByRole('button', { name: 'Snacks' }))
    await userEvent.selectOptions(screen.getByLabelText('Filter by platform'), '2')
    await userEvent.selectOptions(screen.getByLabelText('Sort products'), 'price')
    expect(h.onCategory).toHaveBeenCalledWith('Snacks')
    expect(h.onPlatform).toHaveBeenCalledWith('2')
    expect(h.onSort).toHaveBeenCalledWith('price')
  })
})

describe('RecommendationCard', () => {
  const rec = (over = {}) => ({ product: product(1, { name: 'Milk' }), best_platform: 'Zepto', lowest_price: 62, recorded_low: 60, at_recorded_low: false, alternatives: [], meta: { data_source: 'demo' }, ...over })
  it('explains each recommendation from backend fields', () => {
    expect(buildReasons(rec())).toEqual(['Zepto currently has the lowest price: ₹62.00.', 'The lowest price recorded so far was ₹60.00, so the price has been lower before.'])
    expect(buildReasons(rec({ at_recorded_low: true }))[1]).toMatch(/good time to buy/)
    expect(buildReasons(rec({ at_recorded_low: null, recorded_low: null }))[1]).toMatch(/not enough price history/)
    expect(buildReasons(rec({ best_platform: null, lowest_price: null, at_recorded_low: null, recorded_low: null }))).toHaveLength(1)
  })
  it('renders alternatives with links, and says so when there are none', () => {
    const { rerender } = wrap(<RecommendationCard data={rec({ alternatives: [{ product: product(2, { name: 'Toned Milk' }), lowest_price: 50, best_platform: 'Blinkit', unit_saving_percent: 12.5 }] })} />)
    expect(screen.getByRole('link', { name: /Toned Milk/ })).toHaveAttribute('href', '/compare/2')
    expect(screen.getByText(/12.5% less per unit/)).toBeInTheDocument()
    rerender(<MemoryRouter><RecommendationCard data={rec()} /></MemoryRouter>)
    expect(screen.getByText(/No cheaper-per-unit alternative/)).toBeInTheDocument()
  })
  it('marks demo-based recommendations DEMO', () => {
    wrap(<RecommendationCard data={rec()} />)
    expect(screen.getByTestId('price-status')).toHaveTextContent('DEMO')
  })
})

describe('BudgetSummary', () => {
  it('computes savings only from complete platforms', () => {
    expect(basketSavings(planFixture())).toEqual({ acrossPlatforms: 12, splitExtra: null })
    const split = planFixture({ split_basket: { ...planFixture().split_basket, total: 110 } })
    expect(basketSavings(split).splitExtra).toBe(14)
    const one = planFixture({ platforms: [planFixture().platforms[0]] })
    expect(basketSavings(one).acrossPlatforms).toBeNull()
  })
  it('shows totals, budget status and the fee/offer caveat', () => {
    render(<BudgetSummary plan={planFixture({ budget: { amount: 100, single_platform: { within_budget: false, remaining: -24 }, split_basket: { within_budget: false, remaining: -24 } } })} />)
    expect(screen.getAllByText('₹124.00', { selector: 'strong' })).toHaveLength(2) // single-platform and split totals
    expect(screen.getAllByText(/over budget by ₹24.00/)).toHaveLength(2)
    expect(screen.getByText(/Offers and delivery fees are not included/)).toBeInTheDocument()
  })
  it('handles a basket no single platform can fulfil', () => {
    const plan = planFixture({ cheapest_single_platform: null, split_basket: { items: [], total: null, unavailable_product_ids: [4] }, platforms: [{ platform_id: 1, platform: 'Blinkit', total: 0, items_found: 0, complete: false }] })
    render(<BudgetSummary plan={plan} />)
    expect(screen.getAllByRole('alert')).toHaveLength(2)
    expect(screen.getByText(/No single platform has every item/)).toBeInTheDocument()
    expect(screen.getByText(/Split-basket total is not available/)).toBeInTheDocument()
    expect(screen.getByText('Incomplete')).toBeInTheDocument()
  })
})

describe('BasketItem', () => {
  const base = { product: product(1, { name: 'Milk' }), quantity: 2, onQuantity: vi.fn(), onRemove: vi.fn() }
  it('accepts whole quantities 1-99 and ignores empty, zero and too-large input', () => {
    const onQuantity = vi.fn()
    render(<ul><BasketItem {...base} onQuantity={onQuantity} line={undefined} /></ul>)
    const input = screen.getByLabelText('Quantity for Milk')
    for (const bad of ['', '0', '-3', '100', '1.5', 'abc']) fireEvent.change(input, { target: { value: bad } })
    expect(onQuantity).not.toHaveBeenCalled()
    fireEvent.change(input, { target: { value: '7' } })
    expect(onQuantity).toHaveBeenCalledWith(7)
    fireEvent.change(input, { target: { value: '99' } })
    expect(onQuantity).toHaveBeenLastCalledWith(99)
  })
  it('lets the box be emptied and retyped, and restores the saved value on blur', async () => {
    const onQuantity = vi.fn()
    render(<ul><BasketItem {...base} onQuantity={onQuantity} line={undefined} /></ul>)
    const input = screen.getByLabelText('Quantity for Milk')
    await userEvent.clear(input)
    expect(input).toHaveValue(null)
    await userEvent.type(input, '4')
    expect(onQuantity).toHaveBeenLastCalledWith(4)
    await userEvent.clear(input)
    await userEvent.tab()
    expect(input).toHaveValue(2) // prop value, since nothing valid was committed
  })
  it('removes, and flags a product no platform sells', async () => {
    const onRemove = vi.fn()
    render(<ul><BasketItem {...base} onRemove={onRemove} line={null} /></ul>)
    expect(screen.getByText(/not available on any platform/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Remove Milk' }))
    expect(onRemove).toHaveBeenCalled()
  })
})

describe('AlertForm', () => {
  it.each([
    [{ productId: '', target: '10' }, /Choose a product/],
    [{ productId: '1', target: '' }, /greater than 0/],
    [{ productId: '1', target: '0' }, /greater than 0/],
    [{ productId: '1', target: '-5' }, /greater than 0/],
    [{ productId: '1', target: 'abc' }, /greater than 0/],
    [{ productId: '1', target: '1000000' }, /too large/]
  ])('rejects %o', (input, msg) => expect(validateAlert(input)).toMatch(msg))

  it('rejects an exact duplicate but allows a different platform', () => {
    const existing = [{ productId: 1, platformId: null, target: 50 }]
    expect(validateAlert({ productId: '1', target: '50' }, existing, '')).toMatch(/already/)
    expect(validateAlert({ productId: '1', target: '50' }, existing, '2')).toBeNull()
  })
  it('creates an alert with the chosen product, platform and target', async () => {
    const onCreate = vi.fn()
    render(<AlertForm products={[product(1, { name: 'Milk' })]} existing={[]} onCreate={onCreate} />)
    await userEvent.selectOptions(screen.getByLabelText('Product'), '1')
    await userEvent.selectOptions(screen.getByLabelText('Alert platform'), '2')
    await userEvent.type(screen.getByLabelText(/Alert me at or below/), '55.5')
    await userEvent.click(screen.getByRole('button', { name: 'Create alert' }))
    expect(onCreate).toHaveBeenCalledWith({ productId: 1, productName: 'Milk', platformId: 2, target: 55.5 })
  })
  it('shows a validation error and does not create', async () => {
    const onCreate = vi.fn()
    render(<AlertForm products={[product(1)]} existing={[]} onCreate={onCreate} />)
    await userEvent.click(screen.getByRole('button', { name: 'Create alert' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Choose a product')
    expect(onCreate).not.toHaveBeenCalled()
  })
})

describe('NotificationPanel', () => {
  it('says so when there is nothing to report', () => {
    wrap(<NotificationPanel drops={[]} reached={[]} nameById={{}} />)
    expect(screen.getByRole('status')).toHaveTextContent(/No price drops recorded/)
  })
  it('lists drops with source status and reached targets', () => {
    const drops = [{ product_id: 1, platform_id: 2, previous_price: 70, current_price: 62, drop_percent: 11.43, source: 'demo', recorded_at: '2026-10-08T10:00:00Z' }]
    wrap(<NotificationPanel drops={drops} nameById={{ 1: 'Milk' }} reached={[{ id: 'a', productName: 'Atta', target: 300, currentPrice: 259, platform: 'Zepto' }]} />)
    expect(screen.getByRole('link', { name: 'Milk' })).toHaveAttribute('href', '/compare/1')
    expect(screen.getByText(/11.43%/)).toBeInTheDocument()
    expect(screen.getByTestId('price-status')).toHaveTextContent('DEMO')
    expect(screen.getByText(/reached your target of ₹300.00/)).toBeInTheDocument()
  })
})

describe('Navbar', () => {
  it('links to every page', () => {
    wrap(<Navbar />)
    const hrefs = screen.getAllByRole('link').map((a) => a.getAttribute('href'))
    expect(hrefs).toEqual(expect.arrayContaining(['/', '/compare', '/recommendations', '/budget', '/alerts', '/assistant']))
  })
  it('the mobile toggle really opens and closes the menu', async () => {
    wrap(<Navbar />)
    const toggle = screen.getByRole('button', { name: 'Toggle navigation' })
    const menu = document.getElementById('scNavbarContent')
    expect(menu).not.toHaveClass('show')
    await userEvent.click(toggle)
    expect(menu).toHaveClass('show')
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    await userEvent.click(within(menu).getByRole('link', { name: 'Alerts' }))
    expect(menu).not.toHaveClass('show')
  })
})
