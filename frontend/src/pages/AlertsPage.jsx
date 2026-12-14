import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import AlertForm from '../components/AlertForm'
import NotificationPanel from '../components/NotificationPanel'
import PriceStatusBadge from '../components/PriceStatusBadge'
import ErrorMessage from '../components/ErrorMessage'
import { getPriceDrops, getProducts } from '../services/api'
import { useApi } from '../hooks/useApi'
import { useComparisons } from '../hooks/useComparisons'
import { useLocalStorage } from '../hooks/useLocalStorage'
import { summarizeComparison } from '../utils/comparison'
import { formatPrice } from '../utils/format'
import { formatDate } from '../utils/date'
import { platformById } from '../utils/platforms'
import { sourceLabel } from '../utils/priceStatus'

const isList = (v) => Array.isArray(v)
const MIN_PERCENTS = [1, 5, 10]

/** Where an alert stands, given the current comparison summary. Exported for tests. */
export function alertState(alert, pricing) {
  if (!pricing) return 'LOADING'
  if (pricing.price == null) return 'NO_PRICE'
  return pricing.price <= alert.target ? 'REACHED' : 'WATCHING'
}

function AlertsPage() {
  const [alerts, setAlerts] = useLocalStorage('sc.alerts', [], isList)
  const [history, setHistory] = useLocalStorage('sc.alertHistory', [], isList)
  const [minPercent, setMinPercent] = useState(5)

  const products = useApi(() => getProducts({ page: 1, per_page: 50 }), [])
  const list = products.data ? products.data.products : []
  const nameById = useMemo(() => Object.fromEntries(list.map((p) => [p.id, p.name])), [list])
  const drops = useApi(() => getPriceDrops({ minPercent }), [minPercent])

  const ids = useMemo(() => [...new Set(alerts.map((a) => a.productId))], [alerts])
  const comparisons = useComparisons(ids)

  const rows = alerts.map((a) => {
    const data = comparisons.byId[a.productId]
    const pricing = data ? summarizeComparison(data, a.platformId || '') : comparisons.errors[a.productId] ? { price: null } : null
    return { alert: a, pricing, state: alertState(a, pricing) }
  })

  // Log the first time a target is reached (once per alert) into the history.
  useEffect(() => {
    const fresh = rows.filter((r) => r.state === 'REACHED' && !history.some((h) => h.alertId === r.alert.id))
    if (fresh.length === 0) return
    setHistory((prev) => [
      ...fresh.filter((r) => !prev.some((h) => h.alertId === r.alert.id)).map((r) => ({
        alertId: r.alert.id, productName: r.alert.productName, target: r.alert.target, price: r.pricing.price,
        platform: r.pricing.platform, status: r.pricing.status, source: r.pricing.source, updatedAt: r.pricing.updatedAt,
        reachedAt: new Date().toISOString()
      })),
      ...prev
    ])
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [comparisons.byId, alerts])

  const reached = rows.filter((r) => r.state === 'REACHED').map((r) => ({ id: r.alert.id, productName: r.alert.productName, target: r.alert.target, currentPrice: r.pricing.price, platform: r.pricing.platform }))
  const create = (a) => setAlerts((prev) => [...prev, { ...a, id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`, createdAt: new Date().toISOString() }])
  const remove = (id) => setAlerts((prev) => prev.filter((a) => a.id !== id))

  return (
    <div className="container py-4">
      <h1 className="h3">Deal &amp; Alert Centre</h1>
      <p className="text-muted">Target prices are saved in this browser only and checked whenever you open this page. Price-drop notifications come from the recorded price history.</p>

      {products.error && <ErrorMessage message={products.error.message} onRetry={products.reload} />}

      <div className="row g-4">
        <div className="col-lg-4">
          <AlertForm products={list} existing={alerts} onCreate={create} />
        </div>

        <div className="col-lg-8">
          <div className="sc-panel mb-4">
            <h3 className="h5">Your alerts</h3>
            {alerts.length === 0 ? (
              <p className="text-muted small mb-0">No alerts yet. Create one to watch a price.</p>
            ) : (
              <div className="table-responsive">
                <table className="table table-sm align-middle mb-0">
                  <thead><tr><th>Product</th><th>Target</th><th>Now</th><th>Status</th><th></th></tr></thead>
                  <tbody>
                    {rows.map(({ alert: a, pricing, state }) => (
                      <tr key={a.id}>
                        <td><Link to={`/compare/${a.productId}`}>{a.productName}</Link><div className="small text-muted">{a.platformId ? (platformById(a.platformId) || {}).name : 'Any platform'}</div></td>
                        <td>{formatPrice(a.target)}</td>
                        <td>
                          {pricing && pricing.price != null ? (
                            <>
                              {formatPrice(pricing.price)}
                              <div><PriceStatusBadge status={pricing.status} source={pricing.source} updatedAt={pricing.updatedAt} showDetails /></div>
                            </>
                          ) : state === 'LOADING' ? 'Loading...' : '—'}
                        </td>
                        <td>
                          <span className={`badge ${state === 'REACHED' ? 'text-bg-success' : 'text-bg-secondary'}`}>
                            {{ REACHED: 'Target reached', WATCHING: 'Watching', NO_PRICE: 'No price available', LOADING: 'Checking' }[state]}
                          </span>
                        </td>
                        <td><button type="button" className="btn btn-outline-danger btn-sm" onClick={() => remove(a.id)} aria-label={`Delete alert for ${a.productName}`}>Delete</button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {Object.keys(comparisons.errors).length > 0 && <div className="mt-2"><ErrorMessage message="Some prices could not be checked." onRetry={comparisons.reload} /></div>}
          </div>

          <div className="d-flex align-items-center gap-2 mb-2">
            <label htmlFor="min-percent" className="small mb-0">Show price drops of at least</label>
            <select id="min-percent" className="form-select form-select-sm sc-select-auto" value={minPercent} onChange={(e) => setMinPercent(Number(e.target.value))}>
              {MIN_PERCENTS.map((p) => (<option key={p} value={p}>{p}%</option>))}
            </select>
          </div>
          {drops.error ? (
            drops.error.code === 'MOCK_UNSUPPORTED' ? <p className="text-muted small">{drops.error.message}</p> : <ErrorMessage message={`Price-drop notifications unavailable: ${drops.error.message}`} onRetry={drops.reload} />
          ) : drops.loading ? (
            <p className="text-muted small">Loading notifications...</p>
          ) : (
            <NotificationPanel drops={drops.data.alerts} nameById={nameById} reached={reached} />
          )}

          <div className="sc-panel mt-4">
            <div className="d-flex justify-content-between align-items-center">
              <h3 className="h5 mb-0">Alert history</h3>
              {history.length > 0 && <button type="button" className="btn btn-link btn-sm p-0" onClick={() => setHistory([])}>Clear history</button>}
            </div>
            {history.length === 0 ? <p className="text-muted small mt-2 mb-0">No alert has reached its target yet.</p> : (
              <ul className="list-unstyled small mt-2 mb-0">
                {history.map((h) => (
                  <li key={h.alertId} className="py-1 border-top">
                    {h.productName}: {formatPrice(h.price)} on {h.platform} (target {formatPrice(h.target)}), {formatDate(h.reachedAt)} · {sourceLabel(h.source)} · {h.status}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

export default AlertsPage
