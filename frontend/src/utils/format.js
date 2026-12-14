/** Rupee formatting. Missing / non-numeric values render as an em dash, never as ₹0. */
export function formatPrice(value) {
  if (value === null || value === undefined || value === '' || Number.isNaN(Number(value))) return '—'
  return `₹${Number(value).toFixed(2)}`
}

export function formatPack(product) {
  return `${product.quantity}${product.unit}`
}

export function pluralize(count, word) {
  return `${count} ${word}${count === 1 ? '' : 's'}`
}
