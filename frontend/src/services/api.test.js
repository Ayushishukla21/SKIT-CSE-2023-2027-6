import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { getProductPrediction, getProductHistory, ApiError } from './api'

const json = (body, status = 200) => Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body) })

describe('api.js prediction/history requests', () => {
  beforeEach(() => {
    globalThis.fetch = vi.fn()
  })
  afterEach(() => vi.restoreAllMocks())

  it('builds the prediction URL with platform_id and days', async () => {
    fetch.mockReturnValue(json({ predictions: [] }))
    await getProductPrediction(5, 2, 30)
    const url = new URL(fetch.mock.calls[0][0])
    expect(url.pathname).toBe('/api/products/5/prediction')
    expect(url.searchParams.get('platform_id')).toBe('2')
    expect(url.searchParams.get('days')).toBe('30')
  })

  it('omits days when not provided', async () => {
    fetch.mockReturnValue(json({ predictions: [] }))
    await getProductPrediction(5, 2)
    expect(new URL(fetch.mock.calls[0][0]).searchParams.has('days')).toBe(false)
  })

  it('turns the backend 404 PREDICTION_UNAVAILABLE body into an ApiError with that code', async () => {
    fetch.mockReturnValue(json({ error: { code: 'PREDICTION_UNAVAILABLE', message: 'not yet' } }, 404))
    await expect(getProductPrediction(1)).rejects.toMatchObject({ code: 'PREDICTION_UNAVAILABLE', status: 404, message: 'not yet' })
  })

  it('maps network failure to NETWORK_ERROR', async () => {
    fetch.mockRejectedValue(new TypeError('fail'))
    await expect(getProductHistory(1)).rejects.toBeInstanceOf(ApiError)
    await expect(getProductHistory(1)).rejects.toMatchObject({ code: 'NETWORK_ERROR' })
  })
})

import { getRecommendations, planBasket, getPriceDrops, getCollectionStatus, askAssistant } from './api'

describe('api.js version 2 requests', () => {
  beforeEach(() => { globalThis.fetch = vi.fn() })

  it('builds the recommendations URL', async () => {
    fetch.mockReturnValue(json({}))
    await getRecommendations(7)
    expect(new URL(fetch.mock.calls[0][0]).pathname).toBe('/api/products/7/recommendations')
  })
  it('encodes the basket as id:quantity pairs and sends the budget', async () => {
    fetch.mockReturnValue(json({}))
    await planBasket([{ productId: 1, quantity: 2 }, { productId: 4, quantity: 1 }], 300)
    const url = new URL(fetch.mock.calls[0][0])
    expect(url.pathname).toBe('/api/basket')
    expect(url.searchParams.get('items')).toBe('1:2,4:1')
    expect(url.searchParams.get('budget')).toBe('300')
  })
  it('omits the budget when none is given', async () => {
    fetch.mockReturnValue(json({}))
    await planBasket([{ productId: 1, quantity: 1 }])
    expect(new URL(fetch.mock.calls[0][0]).searchParams.has('budget')).toBe(false)
  })
  it('sends price-drop filters', async () => {
    fetch.mockReturnValue(json({ alerts: [] }))
    await getPriceDrops({ minPercent: 10, productId: 3 })
    const q = new URL(fetch.mock.calls[0][0]).searchParams
    expect([q.get('min_percent'), q.get('product_id')]).toEqual(['10', '3'])
  })
  it('reads collection status', async () => {
    fetch.mockReturnValue(json({ platforms: [] }))
    await getCollectionStatus()
    expect(new URL(fetch.mock.calls[0][0]).pathname).toBe('/api/collection/status')
  })
  it('surfaces backend error codes (e.g. invalid basket) as ApiError', async () => {
    fetch.mockReturnValue(json({ error: { code: 'INVALID_PARAMETER', message: 'bad items' } }, 400))
    await expect(planBasket([{ productId: 1, quantity: 1 }])).rejects.toMatchObject({ code: 'INVALID_PARAMETER', status: 400 })
  })
  it('maps non-JSON responses to an internal error', async () => {
    fetch.mockReturnValue(Promise.resolve({ ok: false, status: 502, json: () => Promise.reject(new Error('html')) }))
    await expect(getCollectionStatus()).rejects.toMatchObject({ code: 'INTERNAL_SERVER_ERROR', status: 502 })
  })
  it('the assistant is reported unavailable, never answered locally', async () => {
    await expect(askAssistant('hi')).rejects.toMatchObject({ code: 'CHATBOT_UNAVAILABLE' })
    expect(fetch).not.toHaveBeenCalled()
  })
})
