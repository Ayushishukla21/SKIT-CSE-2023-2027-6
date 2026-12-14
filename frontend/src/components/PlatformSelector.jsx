import { PLATFORMS } from '../utils/platforms'

function PlatformSelector({ value, onChange, label = 'Filter by platform', allLabel = 'All Platforms', platforms = PLATFORMS }) {
  return (
    <select
      className="form-select form-select-sm sc-select-auto"
      aria-label={label}
      value={value}
      onChange={(e) => onChange(e.target.value)}
    >
      <option value="">{allLabel}</option>
      {platforms.map((p) => (
        <option key={p.id} value={p.id}>
          {p.name}
        </option>
      ))}
    </select>
  )
}

export default PlatformSelector
