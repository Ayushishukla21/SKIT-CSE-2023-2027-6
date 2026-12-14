import PlatformSelector from './PlatformSelector'
import { SORTS } from '../utils/comparison'

/** Category chips + platform filter + sort. Fully controlled: the parent owns the state. */
function ProductFilters({ categories, category, onCategory, platformId, onPlatform, sort, onSort }) {
  return (
    <div className="d-flex flex-wrap align-items-center gap-2">
      {categories.length > 1 && (
        <div className="d-flex flex-wrap gap-2" role="group" aria-label="Filter by category">
          {['', ...categories].map((c) => (
            <button
              key={c || 'all'}
              type="button"
              className={`btn btn-sm ${category === c ? 'btn-forest' : 'btn-outline-forest'}`}
              aria-pressed={category === c}
              onClick={() => onCategory(c)}
            >
              {c || 'All'}
            </button>
          ))}
        </div>
      )}
      <PlatformSelector value={platformId} onChange={onPlatform} label="Filter by platform" allLabel="Any platform" />
      <select
        className="form-select form-select-sm sc-select-auto"
        aria-label="Sort products"
        value={sort}
        onChange={(e) => onSort(e.target.value)}
      >
        {Object.entries(SORTS).map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
    </div>
  )
}

export default ProductFilters
