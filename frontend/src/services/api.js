/**
 * Central API service layer.
 *
 * Every function here matches docs/API_CONTRACT.md section 6 EXACTLY:
 *   getHealth()
 *   getProducts({ page, per_page, category })
 *   getProductById(id)
 *   searchProducts(query, limit)
 *   compareProduct(id)
 *   getProductHistory(id, platformId)
 *
 * Version 2 additions (docs/API_CONTRACT.md section 3.8, implemented by the backend in
 * December 2026 and awaiting joint sign-off): getRecommendations, planBasket,
 * getPriceDrops, getCollectionStatus. They never run in mock mode: nothing is invented.
 *
 * Components must never call fetch/axios directly and must never import
 * mockData.js directly — everything goes through this file.
 *
 * Switching between mock data and the real Flask backend is controlled
 * entirely by the VITE_USE_MOCK env variable.
 */

import * as mock from './mockData'

const USE_MOCK = import.meta.env.VITE_USE_MOCK === 'true'
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:5000').replace(/\/+$/, '')

/** True only when VITE_USE_MOCK=true. The UI shows a banner whenever this is on. */
export const isMockMode = USE_MOCK

/**
 * Standard error shape thrown by every function in this file.
 * Always carries a `code` (matches API_CONTRACT.md error codes) and a
 * human-readable `message`, so pages never need to parse raw responses.
 */
export class ApiError extends Error {
  constructor(code, message, status) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
  }
}

function buildUrl(path, params = {}) {
  const url = new URL(`${API_BASE_URL}/api${path}`)
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      url.searchParams.set(key, value)
    }
  })
  return url.toString()
}

async function request(path, params = {}) {
  let response
  try {
    response = await fetch(buildUrl(path, params))
  } catch (err) {
    throw new ApiError(
      'NETWORK_ERROR',
      'Unable to reach the server. Please check your connection and try again.'
    )
  }

  let data
  try {
    data = await response.json()
  } catch (err) {
    throw new ApiError('INTERNAL_SERVER_ERROR', 'Received an invalid response from the server.', response.status)
  }

  if (!response.ok) {
    const errorInfo = data && data.error ? data.error : {}
    throw new ApiError(
      errorInfo.code || 'INTERNAL_SERVER_ERROR',
      errorInfo.message || 'Something went wrong. Please try again later.',
      response.status
    )
  }

  return data
}

/* ---------------------------------------------------------------- */
/* GET /api/health                                                   */
/* ---------------------------------------------------------------- */
export async function getHealth() {
  if (USE_MOCK) {
    return mock.mockGetHealth()
  }
  return request('/health')
}

/* ---------------------------------------------------------------- */
/* GET /api/products                                                 */
/* ---------------------------------------------------------------- */
export async function getProducts({ page = 1, per_page = 20, category } = {}) {
  if (USE_MOCK) {
    return mock.mockGetProducts({ page, per_page, category })
  }
  return request('/products', { page, per_page, category })
}

/* ---------------------------------------------------------------- */
/* GET /api/products/<id>                                            */
/* ---------------------------------------------------------------- */
export async function getProductById(id) {
  if (USE_MOCK) {
    return mock.mockGetProductById(id)
  }
  return request(`/products/${encodeURIComponent(id)}`)
}

/* ---------------------------------------------------------------- */
/* GET /api/products/search                                          */
/* ---------------------------------------------------------------- */
export async function searchProducts(query, limit = 20) {
  if (USE_MOCK) {
    return mock.mockSearchProducts(query, limit)
  }
  return request('/products/search', { q: query, limit })
}

/* ---------------------------------------------------------------- */
/* GET /api/products/<id>/compare                                    */
/* ---------------------------------------------------------------- */
export async function compareProduct(id) {
  if (USE_MOCK) {
    return mock.mockCompareProduct(id)
  }
  return request(`/products/${encodeURIComponent(id)}/compare`)
}

/* ---------------------------------------------------------------- */
/* GET /api/products/<id>/history[?platform_id=<id>]                 */
/* ---------------------------------------------------------------- */
export async function getProductHistory(id, platformId) {
  if (USE_MOCK) {
    // No mock history exists by design — never fabricate price history.
    throw new ApiError('MOCK_UNSUPPORTED', 'Price history is not available in mock mode.')
  }
  return request(`/products/${encodeURIComponent(id)}/history`, { platform_id: platformId })
}

/* ---------------------------------------------------------------- */
/* GET /api/products/<id>/prediction[?platform_id=<id>&days=<n>]     */
/* Backend currently answers 404 PREDICTION_UNAVAILABLE (ML model not */
/* integrated). The UI keys off that error code, not the HTTP status. */
/* ---------------------------------------------------------------- */
export async function getProductPrediction(id, platformId, days) {
  if (USE_MOCK) {
    // Never fabricate predictions in mock mode.
    throw new ApiError('PREDICTION_UNAVAILABLE', 'Price prediction is not available in mock mode.', 404)
  }
  return request(`/products/${encodeURIComponent(id)}/prediction`, { platform_id: platformId, days })
}


/* ================================================================ */
/* Version 2 endpoints (API_CONTRACT.md 3.8). Backend-only: in mock  */
/* mode they fail with MOCK_UNSUPPORTED instead of inventing data.   */
/* ================================================================ */
function mockUnsupported(what) {
  return new ApiError('MOCK_UNSUPPORTED', `${what} is not available in mock mode.`)
}

/* GET /api/products/<id>/recommendations */
export async function getRecommendations(id) {
  if (USE_MOCK) throw mockUnsupported('Recommendations')
  return request(`/products/${encodeURIComponent(id)}/recommendations`)
}

/* GET /api/basket?items=1:2,4:1&budget=300 — items: [{ productId, quantity }] */
export async function planBasket(items, budget) {
  if (USE_MOCK) throw mockUnsupported('The budget planner')
  const encoded = items.map((i) => `${i.productId}:${i.quantity}`).join(',')
  return request('/basket', { items: encoded, budget })
}

/* GET /api/alerts/price-drops?min_percent=5&product_id=1 */
export async function getPriceDrops({ minPercent, productId } = {}) {
  if (USE_MOCK) throw mockUnsupported('Price-drop alerts')
  return request('/alerts/price-drops', { min_percent: minPercent, product_id: productId })
}

/* GET /api/collection/status */
export async function getCollectionStatus() {
  if (USE_MOCK) throw mockUnsupported('Source status')
  return request('/collection/status')
}

/*
 * Shopping assistant. The backend has no chat endpoint (the chatbot engine exists only as a
 * Python module in data_pipeline/), so this always reports unavailable. When an endpoint is
 * agreed, replace the body with a request() call; the chat page needs no other change.
 */
export async function askAssistant() {
  throw new ApiError('CHATBOT_UNAVAILABLE', 'The shopping assistant backend is not connected yet.')
}
