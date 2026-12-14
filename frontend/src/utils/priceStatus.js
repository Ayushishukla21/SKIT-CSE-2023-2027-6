/**
 * One place that decides how a price is labelled. Rules (conservative on purpose):
 *   UNAVAILABLE  platform has no price / not in stock / no data
 *   DEMO         source is "demo", or the source is not reported (never claim live)
 *   STALE        real source (manual / authorized) but older than STALE_AFTER_HOURS
 *   LIVE         real source and fresh
 * A per-platform `source` / `updated_at` is used when the API provides it; otherwise the
 * response-level meta.data_source / meta.last_updated is used. The backend reports
 * "demo" for the whole response if ANY price in it is demo, so a mixed response can only
 * ever be labelled DEMO, never LIVE.
 */
export const STALE_AFTER_HOURS = 24

export const SOURCE_LABELS = {
  demo: 'Demo data',
  manual: 'Manual entry',
  authorized: 'Authorized feed'
}

export function sourceLabel(source) {
  return SOURCE_LABELS[source] || 'Source not reported'
}

export function entryStatus(entry, meta, now = Date.now()) {
  if (!entry || entry.noData || entry.available === false || entry.price == null) return 'UNAVAILABLE'
  const source = entry.source ?? (meta && meta.data_source)
  if (!source || source === 'demo') return 'DEMO'
  const updated = entry.updated_at ?? (meta && meta.last_updated)
  const time = updated ? new Date(updated).getTime() : NaN
  if (Number.isNaN(time) || now - time > STALE_AFTER_HOURS * 3600 * 1000) return 'STALE'
  return 'LIVE'
}

export function entrySource(entry, meta) {
  return (entry && entry.source) ?? (meta && meta.data_source) ?? null
}

export function entryUpdatedAt(entry, meta) {
  return (entry && entry.updated_at) ?? (meta && meta.last_updated) ?? null
}
