import { describe, it, expect } from 'vitest'
import { entryStatus, entrySource, sourceLabel } from './priceStatus'

const NOW = new Date('2026-12-13T12:00:00Z').getTime()
const fresh = '2026-12-13T06:00:00Z'
const old = '2026-12-10T06:00:00Z'
const ok = { available: true, price: 10 }

describe('entryStatus', () => {
  it.each([
    [{ noData: true }, 'UNAVAILABLE'],
    [{ available: false, price: 10 }, 'UNAVAILABLE'],
    [{ available: true, price: null }, 'UNAVAILABLE']
  ])('%o is UNAVAILABLE', (entry, expected) => expect(entryStatus(entry, { data_source: 'authorized', last_updated: fresh }, NOW)).toBe(expected))

  it('demo is always DEMO, even when fresh', () => expect(entryStatus(ok, { data_source: 'demo', last_updated: fresh }, NOW)).toBe('DEMO'))
  it('an unreported source is never called LIVE', () => expect(entryStatus(ok, { last_updated: fresh }, NOW)).toBe('DEMO'))
  it('no meta at all is not LIVE', () => expect(entryStatus(ok, undefined, NOW)).toBe('DEMO'))
  it.each(['authorized', 'manual'])('fresh %s data is LIVE', (s) => expect(entryStatus(ok, { data_source: s, last_updated: fresh }, NOW)).toBe('LIVE'))
  it('real data older than 24h is STALE', () => expect(entryStatus(ok, { data_source: 'authorized', last_updated: old }, NOW)).toBe('STALE'))
  it('real data with no timestamp is STALE, not LIVE', () => expect(entryStatus(ok, { data_source: 'authorized' }, NOW)).toBe('STALE'))
  it('per-platform source overrides the response-level one', () => {
    expect(entryStatus({ ...ok, source: 'demo' }, { data_source: 'authorized', last_updated: fresh }, NOW)).toBe('DEMO')
    expect(entryStatus({ ...ok, source: 'authorized', updated_at: fresh }, { data_source: 'demo' }, NOW)).toBe('LIVE')
  })
  it('labels sources and falls back for unknown ones', () => {
    expect(sourceLabel('authorized')).toBe('Authorized feed')
    expect(sourceLabel('nope')).toBe('Source not reported')
    expect(entrySource({}, { data_source: 'manual' })).toBe('manual')
  })
})
