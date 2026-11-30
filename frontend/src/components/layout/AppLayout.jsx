import { Menu } from 'lucide-react'
import { useState } from 'react'
import { Outlet, useLocation } from 'react-router'
import { ROUTES } from '../../constants'
import ServiceStatus from './ServiceStatus.jsx'
import Sidebar from './Sidebar.jsx'

const TITLES = {
  [ROUTES.app]: 'Dashboard',
  [ROUTES.chat]: 'Chat with your assistant',
  [ROUTES.procurement]: 'Procurement',
  [ROUTES.seller]: 'Seller',
  [ROUTES.runs]: 'Plan history',
  [ROUTES.profile]: 'Business profile',
}

export default function AppLayout() {
  const [menuOpen, setMenuOpen] = useState(false)
  const { pathname } = useLocation()
  const isChat = pathname.startsWith(ROUTES.chat)
  const title = isChat
    ? TITLES[ROUTES.chat]
    : pathname.startsWith(ROUTES.procurement)
      ? 'Procurement'
      : pathname.startsWith(ROUTES.threads)
        ? 'Agent conversation'
        : TITLES[pathname.replace(/\/$/, '')] || 'Dashboard'

  return (
    <div className="min-h-screen">
      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-zinc-200 lg:block">
        <Sidebar />
      </aside>

      {/* Mobile drawer */}
      {menuOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <button type="button" className="absolute inset-0 bg-zinc-900/40" onClick={() => setMenuOpen(false)} aria-label="Close menu" />
          <aside className="absolute inset-y-0 left-0 w-72 shadow-pop">
            <Sidebar onClose={() => setMenuOpen(false)} />
          </aside>
        </div>
      )}

      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-4 border-b border-zinc-200 bg-white/85 px-4 backdrop-blur sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMenuOpen(true)}
              className="rounded-md p-1.5 text-zinc-600 hover:bg-zinc-100 lg:hidden"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <h1 className="text-base font-semibold text-zinc-900">{title}</h1>
          </div>
          <ServiceStatus />
        </header>

        <main className={isChat ? 'px-4 py-6 sm:px-6 lg:py-8' : 'mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:py-8'}>
          <Outlet />
        </main>
      </div>
    </div>
  )
}
