import { getCollectionStatus } from '../services/api'
import { useApi } from '../hooks/useApi'
import { formatDate } from '../utils/date'
import ErrorMessage from './ErrorMessage'
import LoadingSpinner from './LoadingSpinner'

const RUN_LABELS = { ok: 'Last run OK', partial: 'Last run partly rejected', failed: 'Last run failed', blocked: 'Source refused access' }

/** Where prices come from, per platform. Reads GET /api/collection/status; never exposes feed URLs. */
function SourceStatusPanel() {
  const { data, error, loading, reload } = useApi(getCollectionStatus, [])

  if (loading) return <LoadingSpinner label="Loading source status..." />
  if (error) {
    const unsupported = error.code === 'MOCK_UNSUPPORTED'
    return unsupported ? (
      <p className="text-muted small mb-0" role="status">Source status is not available in mock mode.</p>
    ) : (
      <ErrorMessage message={`Source status unavailable: ${error.message}`} onRetry={reload} />
    )
  }

  const platforms = data.platforms || []
  const connected = platforms.filter((p) => p.access_configured).length

  return (
    <div className="sc-source-panel">
      <p className="small mb-2" role="status">
        {connected === 0
          ? 'No live price feed is connected. Every price shown is demo data.'
          : `${connected} of ${platforms.length} platforms have an authorized feed connected.`}
        {data.pincode ? ` Delivery pincode: ${data.pincode}.` : ''}
      </p>
      <ul className="list-unstyled mb-0 small">
        {platforms.map((p) => (
          <li key={p.platform_id} className="d-flex flex-wrap justify-content-between gap-2 py-1 border-top">
            <span className="fw-semibold">{p.platform}</span>
            <span className="text-muted">
              {p.access_configured ? 'Feed connected' : 'No feed (demo data)'}
              {p.last_run ? ` · ${RUN_LABELS[p.last_run.status] || p.last_run.status}, ${formatDate(p.last_run.started_at)}` : ''}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

export default SourceStatusPanel
