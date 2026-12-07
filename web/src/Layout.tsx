import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import Logo from './components/Logo'
import { Toaster } from './components/toast'

const LINKS = [
  { to: '/', label: 'Home' },
  { to: '/workspace', label: 'Workspace' },
  { to: '/runs', label: 'Runs' },
  { to: '/evals', label: 'Evals' },
]

/** True once the page has scrolled a few pixels (drives the nav's hairline border). */
function useScrolled(threshold = 4): boolean {
  const [scrolled, setScrolled] = useState(false)
  useEffect(() => {
    const update = () => setScrolled(window.scrollY > threshold)
    update()
    window.addEventListener('scroll', update, { passive: true })
    return () => window.removeEventListener('scroll', update)
  }, [threshold])
  return scrolled
}

/** Jump to the top when the path changes (query-string changes such as ?scene= keep the position). */
function ScrollToTop() {
  const { pathname } = useLocation()
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])
  return null
}

export default function Layout() {
  const scrolled = useScrolled()
  return (
    <div className="app">
      <ScrollToTop />
      <a className="skip-link" href="#main">
        Skip to content
      </a>

      <header className={`nav${scrolled ? ' is-scrolled' : ''}`}>
        <div className="nav-inner">
          <Link to="/" className="nav-brand" aria-label="Luna home">
            <Logo size={22} />
          </Link>

          <nav aria-label="Main">
            <ul className="nav-links">
              {LINKS.map((l) => (
                <li key={l.to}>
                  <NavLink to={l.to} end={l.to === '/'} className="nav-link">
                    {l.label}
                  </NavLink>
                </li>
              ))}
            </ul>
          </nav>

          <Link to="/workspace" className="btn btn-primary btn-sm nav-cta">
            Open workspace
          </Link>
        </div>
      </header>

      <main id="main" className="main" tabIndex={-1}>
        <Outlet />
      </main>

      <footer className="footer">
        <div className="container footer-inner">
          <p className="footer-note">
            <span aria-hidden="true">
              <Logo size={16} wordmark={false} />
            </span>
            <span>Luna · synthetic scenes only · Luna suggests, the geometry code checks.</span>
          </p>
          <Link to="/evals" className="link-more">
            See the evals
          </Link>
        </div>
      </footer>

      <Toaster />
    </div>
  )
}
