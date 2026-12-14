/** Fixed platform IDs (API_CONTRACT.md section 1). Colours are used by charts only. */
export const PLATFORMS = [
  { id: 1, name: 'Blinkit', color: '#e8a33d' },
  { id: 2, name: 'Zepto', color: '#7b2cbf' },
  { id: 3, name: 'Instamart', color: '#e76f51' },
  { id: 4, name: 'Flipkart Minutes', color: '#2d6a4f' }
]

export const platformById = (id) => PLATFORMS.find((p) => p.id === Number(id))
