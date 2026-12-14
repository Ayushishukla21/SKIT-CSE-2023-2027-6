import { useState } from 'react'
import { NavLink, Link } from 'react-router-dom'

const LINKS = [
  { to: '/', label: 'Home', end: true },
  { to: '/compare', label: 'Compare Prices' },
  { to: '/recommendations', label: 'Recommendations' },
  { to: '/budget', label: 'Budget Planner' },
  { to: '/alerts', label: 'Alerts' },
  { to: '/assistant', label: 'Assistant' }
]

function Navbar() {
  // React state, not Bootstrap's JS: the app never loads bootstrap.bundle, so data-bs-toggle did nothing.
  const [open, setOpen] = useState(false)
  const close = () => setOpen(false)

  return (
    <nav className="navbar navbar-expand-lg sc-navbar sticky-top">
      <div className="container">
        <Link className="sc-brand navbar-brand" to="/" onClick={close}>
          <svg width="26" height="26" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
            <path d="M3 4h2l2.4 12.2a2 2 0 0 0 2 1.6h7.2a2 2 0 0 0 2-1.6L21 8H6" stroke="#1B4332" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
            <circle cx="9.5" cy="20.5" r="1.4" fill="#1B4332" />
            <circle cx="17.5" cy="20.5" r="1.4" fill="#1B4332" />
          </svg>
          SmartCart AI
        </Link>

        <button
          className="navbar-toggler"
          type="button"
          aria-controls="scNavbarContent"
          aria-expanded={open}
          aria-label="Toggle navigation"
          onClick={() => setOpen((v) => !v)}
        >
          <span className="navbar-toggler-icon"></span>
        </button>

        <div className={`navbar-collapse collapse${open ? ' show' : ''}`} id="scNavbarContent">
          <ul className="navbar-nav ms-auto align-items-lg-center gap-lg-1">
            {LINKS.map((l) => (
              <li className="nav-item" key={l.to}>
                <NavLink
                  to={l.to}
                  end={l.end}
                  onClick={close}
                  className={({ isActive }) => `nav-link sc-nav-link${isActive ? ' active' : ''}`}
                >
                  {l.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </nav>
  )
}

export default Navbar
