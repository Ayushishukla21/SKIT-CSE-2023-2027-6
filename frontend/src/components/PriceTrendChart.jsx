import { formatDate } from '../utils/date'
import { PLATFORMS } from '../utils/platforms'

const hasPrice = (row) => row.available !== false && row.price != null

/**
 * Multi-series SVG line chart of price history rows ({ platform_id, price, available, recorded_at }).
 * Unavailable observations leave a gap (never a fake ₹0). Fewer than two priced points: a note, no chart.
 */
function PriceTrendChart({ rows }) {
  const points = rows.filter(hasPrice)
  if (points.length < 2) {
    return (
      <p className="text-muted small mb-3" role="status">
        Not enough priced observations to draw a chart yet. Recorded entries are listed below.
      </p>
    )
  }

  const W = 640
  const H = 220
  const pad = { top: 16, right: 16, bottom: 28, left: 52 }
  const times = rows.map((r) => new Date(r.recorded_at).getTime())
  const tMin = Math.min(...times)
  const tMax = Math.max(...times)
  const prices = points.map((r) => Number(r.price))
  let pMin = Math.min(...prices)
  let pMax = Math.max(...prices)
  if (pMin === pMax) {
    pMin -= 1
    pMax += 1
  }
  const x = (t) => pad.left + (tMax === tMin ? 0.5 : (t - tMin) / (tMax - tMin)) * (W - pad.left - pad.right)
  const y = (p) => pad.top + (1 - (p - pMin) / (pMax - pMin)) * (H - pad.top - pad.bottom)

  const series = PLATFORMS.map((platform) => {
    const own = rows.filter((r) => r.platform_id === platform.id)
    // Split into segments so unavailable/null entries leave a gap instead of a fake ₹0 point.
    const segments = []
    let current = []
    own.forEach((r) => {
      if (hasPrice(r)) {
        current.push([x(new Date(r.recorded_at).getTime()), y(Number(r.price))])
      } else if (current.length) {
        segments.push(current)
        current = []
      }
    })
    if (current.length) segments.push(current)
    return { platform, segments }
  }).filter((s) => s.segments.length)

  const ticks = [pMin, (pMin + pMax) / 2, pMax]

  return (
    <div className="sc-history-chart mb-3">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Price history chart" className="w-100">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.left} x2={W - pad.right} y1={y(t)} y2={y(t)} stroke="#dfe6e1" />
            <text x={pad.left - 6} y={y(t) + 4} textAnchor="end" fontSize="11" fill="#52605a">
              ₹{t.toFixed(0)}
            </text>
          </g>
        ))}
        <text x={pad.left} y={H - 8} fontSize="11" fill="#52605a">
          {formatDate(new Date(tMin).toISOString()).split(',')[0]}
        </text>
        <text x={W - pad.right} y={H - 8} fontSize="11" fill="#52605a" textAnchor="end">
          {formatDate(new Date(tMax).toISOString()).split(',')[0]}
        </text>
        {series.map(({ platform, segments }) =>
          segments.map((seg, i) => (
            <g key={`${platform.id}-${i}`}>
              {seg.length > 1 && (
                <polyline fill="none" stroke={platform.color} strokeWidth="2" points={seg.map((p) => p.join(',')).join(' ')} />
              )}
              {seg.map((p, j) => (
                <circle key={j} cx={p[0]} cy={p[1]} r="3.5" fill={platform.color} />
              ))}
            </g>
          ))
        )}
      </svg>
      <div className="d-flex flex-wrap gap-3 small">
        {series.map(({ platform }) => (
          <span key={platform.id} className="d-inline-flex align-items-center gap-1">
            <span className="sc-history-dot" style={{ backgroundColor: platform.color }} />
            {platform.name}
          </span>
        ))}
      </div>
    </div>
  )
}

export default PriceTrendChart
