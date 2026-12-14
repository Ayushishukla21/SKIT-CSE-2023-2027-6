import { useEffect, useState } from 'react'
import { getProductHistory } from '../services/api'
import { formatDate } from '../utils/date'
import { platformById } from '../utils/platforms'
import { sourceLabel } from '../utils/priceStatus'
import PlatformSelector from './PlatformSelector'
import PriceTrendChart from './PriceTrendChart'


function formatPrice(value) {
  return `₹${Number(value).toFixed(2)}`
}

function hasPrice(row) {
  return row.available !== false && row.price != null
}

function PriceHistory({ productId }) {
  const [platformId, setPlatformId] = useState('')
  const [rows, setRows] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)
  const [retry, setRetry] = useState(0)

  // New product: go back to "All Platforms".
  useEffect(() => {
    setPlatformId('')
  }, [productId])

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(false)
    setRows(null)

    getProductHistory(productId, platformId)
      .then((data) => {
        if (cancelled) return
        setRows(Array.isArray(data && data.history) ? data.history : [])
      })
      .catch(() => {
        if (!cancelled) setError(true)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    // Ignore stale responses after product/filter change or unmount.
    return () => {
      cancelled = true
    }
  }, [productId, platformId, retry])

  // Oldest first from backend; show newest first in the table.
  const tableRows = rows ? [...rows].reverse() : []

  return (
    <section className="mt-4" aria-label="Price History">
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <h3 className="h5 mb-0">Price History</h3>
        <PlatformSelector value={platformId} onChange={setPlatformId} />
      </div>

      <div className="sc-history-card p-3">
        {loading && <p className="text-muted mb-0">Loading price history...</p>}

        {!loading && error && (
          <p className="mb-0">
            <span className="text-danger">Unable to load price history.</span>{' '}
            <button type="button" className="btn btn-link btn-sm p-0 align-baseline" onClick={() => setRetry((n) => n + 1)}>
              Try again
            </button>
          </p>
        )}

        {!loading && !error && rows && rows.length === 0 && (
          <p className="text-muted mb-0">No price history available yet.</p>
        )}

        {!loading && !error && rows && rows.length > 0 && (
          <>
            <PriceTrendChart rows={rows} />
            <div className="table-responsive">
              <table className="table table-sm align-middle mb-0">
                <thead>
                  <tr>
                    <th>Platform</th>
                    <th>Price</th>
                    <th>Date</th>
                    <th>Source</th>
                    <th>Availability</th>
                  </tr>
                </thead>
                <tbody>
                  {tableRows.map((row, i) => {
                    const platform = platformById(row.platform_id)
                    const ok = hasPrice(row)
                    return (
                      <tr key={`${row.platform_id}-${row.recorded_at}-${i}`}>
                        <td>{platform ? platform.name : `Platform ${row.platform_id}`}</td>
                        <td>{ok ? formatPrice(row.price) : <span className="text-muted">Unavailable</span>}</td>
                        <td className="text-nowrap">{formatDate(row.recorded_at) || '—'}</td>
                        <td className="small">{row.source ? sourceLabel(row.source) : '—'}</td>
                        <td>
                          <span className={`badge ${ok ? 'text-bg-success' : 'text-bg-secondary'}`}>
                            {ok ? 'Available' : 'Unavailable'}
                          </span>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </section>
  )
}

export default PriceHistory
