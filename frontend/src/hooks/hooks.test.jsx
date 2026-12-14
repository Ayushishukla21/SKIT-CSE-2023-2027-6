import { describe, it, expect, vi, beforeEach } from 'vitest'
import { renderHook, act, waitFor } from '@testing-library/react'
import { useApi } from './useApi'
import { useLocalStorage } from './useLocalStorage'
import { useDebounce } from './useDebounce'
import { useComparisons, clearComparisonCache } from './useComparisons'
import { compareProduct } from '../services/api'
import { compareFixture } from '../test/fixtures'

vi.mock('../services/api', () => ({ compareProduct: vi.fn() }))

describe('useApi', () => {
  it('loads, then reloads on demand', async () => {
    const fn = vi.fn().mockResolvedValueOnce('a').mockResolvedValueOnce('b')
    const { result } = renderHook(() => useApi(fn, []))
    expect(result.current.loading).toBe(true)
    await waitFor(() => expect(result.current.data).toBe('a'))
    await act(() => result.current.reload())
    expect(result.current.data).toBe('b')
  })
  it('exposes the error and clears data', async () => {
    const { result } = renderHook(() => useApi(() => Promise.reject(new Error('boom')), []))
    await waitFor(() => expect(result.current.error.message).toBe('boom'))
    expect(result.current.data).toBeNull()
  })
  it('ignores a slow response that was superseded by newer inputs', async () => {
    let release
    const slow = new Promise((r) => { release = r })
    const { result, rerender } = renderHook(({ id }) => useApi(() => (id === 1 ? slow : Promise.resolve('second')), [id]), { initialProps: { id: 1 } })
    rerender({ id: 2 })
    await waitFor(() => expect(result.current.data).toBe('second'))
    await act(async () => { release('first') })
    expect(result.current.data).toBe('second')
  })
  it('does nothing while disabled', () => {
    const fn = vi.fn()
    const { result } = renderHook(() => useApi(fn, [], { enabled: false }))
    expect(fn).not.toHaveBeenCalled()
    expect(result.current.loading).toBe(false)
  })
})

describe('useLocalStorage', () => {
  beforeEach(() => localStorage.clear())
  it('persists values', () => {
    const { result } = renderHook(() => useLocalStorage('k', []))
    act(() => result.current[1]([1, 2]))
    expect(JSON.parse(localStorage.getItem('k'))).toEqual([1, 2])
  })
  it('falls back to the initial value for corrupt JSON', () => {
    localStorage.setItem('k', '{not json')
    expect(renderHook(() => useLocalStorage('k', ['init'])).result.current[0]).toEqual(['init'])
  })
  it('falls back when stored data fails validation', () => {
    localStorage.setItem('k', JSON.stringify({ nope: 1 }))
    expect(renderHook(() => useLocalStorage('k', [], Array.isArray)).result.current[0]).toEqual([])
  })
})

describe('useDebounce', () => {
  it('only emits the last value after the delay', () => {
    vi.useFakeTimers()
    const { result, rerender } = renderHook(({ v }) => useDebounce(v, 300), { initialProps: { v: 'a' } })
    rerender({ v: 'b' }); rerender({ v: 'c' })
    expect(result.current).toBe('a')
    act(() => vi.advanceTimersByTime(300))
    expect(result.current).toBe('c')
    vi.useRealTimers()
  })
})

describe('useComparisons', () => {
  beforeEach(() => { clearComparisonCache(); vi.resetAllMocks() })
  it('fetches each product once and serves repeats from cache', async () => {
    compareProduct.mockResolvedValue(compareFixture())
    const { result, rerender } = renderHook(({ ids }) => useComparisons(ids), { initialProps: { ids: [1, 2] } })
    await waitFor(() => expect(result.current.loading).toBe(false))
    expect(compareProduct).toHaveBeenCalledTimes(2)
    rerender({ ids: [2, 1] })
    await waitFor(() => expect(Object.keys(result.current.byId)).toHaveLength(2))
    expect(compareProduct).toHaveBeenCalledTimes(2)
  })
  it('reports per-product failures without inventing data', async () => {
    compareProduct.mockImplementation((id) => (id === 2 ? Promise.reject(new Error('down')) : Promise.resolve(compareFixture())))
    const { result } = renderHook(() => useComparisons([1, 2]))
    await waitFor(() => expect(result.current.loading).toBe(false))
    expect(result.current.byId[1]).toBeDefined()
    expect(result.current.byId[2]).toBeUndefined()
    expect(result.current.errors[2].message).toBe('down')
  })
})
