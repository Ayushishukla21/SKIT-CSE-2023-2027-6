import { describe, it, expect } from 'vitest'
import { summarizeComparison, sortRows } from './comparison'
import { compareFixture, product } from '../test/fixtures'
import { formatPrice, pluralize } from './format'

describe('summarizeComparison', () => {
  it('uses the backend best platform, price and saving', () => {
    expect(summarizeComparison(compareFixture())).toMatchObject({ price: 62, platform: 'Zepto', saving: 6, availableCount: 2, offerDiscount: 2, status: 'DEMO' })
  })
  it('uses the chosen platform own price (and no saving figure)', () => {
    expect(summarizeComparison(compareFixture(), 1)).toMatchObject({ price: 68, platform: 'Blinkit', saving: null })
  })
  it('an unavailable chosen platform has no price and is UNAVAILABLE', () => {
    expect(summarizeComparison(compareFixture(), 3)).toMatchObject({ price: null, status: 'UNAVAILABLE' })
    expect(summarizeComparison(compareFixture(), 4)).toMatchObject({ price: null, status: 'UNAVAILABLE' })
  })
  it('returns null without data', () => expect(summarizeComparison(null)).toBeNull())
})

describe('sortRows', () => {
  const row = (id, name, pricing) => ({ product: product(id, { name }), pricing })
  const rows = [
    row(1, 'Cheap', { price: 10, offerDiscount: 0, availableCount: 2 }),
    row(2, 'None', { price: null, offerDiscount: 0, availableCount: 0 }),
    row(3, 'Dear', { price: 99, offerDiscount: 5, availableCount: 4 }),
    row(4, 'Alpha', { price: 10, offerDiscount: 1, availableCount: 3 })
  ]
  const names = (s) => sortRows(rows, s).map((r) => r.product.name)
  it('name', () => expect(names('name')).toEqual(['Alpha', 'Cheap', 'Dear', 'None']))
  it('price: lowest first, ties by name, unpriced last', () => expect(names('price')).toEqual(['Alpha', 'Cheap', 'Dear', 'None']))
  it('discount: biggest first', () => expect(names('discount')[0]).toBe('Dear'))
  it('availability: most platforms first', () => expect(names('availability')).toEqual(['Dear', 'Alpha', 'Cheap', 'None']))
  it('does not mutate its input', () => { const copy = [...rows]; sortRows(rows, 'price'); expect(rows).toEqual(copy) })
})

describe('format', () => {
  it('never shows a missing price as ₹0', () => { expect(formatPrice(null)).toBe('—'); expect(formatPrice('')).toBe('—'); expect(formatPrice('x')).toBe('—'); expect(formatPrice(0)).toBe('₹0.00') })
  it('pluralizes', () => { expect(pluralize(1, 'product')).toBe('1 product'); expect(pluralize(2, 'product')).toBe('2 products') })
})
