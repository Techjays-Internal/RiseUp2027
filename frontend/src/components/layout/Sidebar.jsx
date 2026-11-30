import { History, LayoutDashboard, LogOut, MessageSquare, ShoppingCart, Store, Warehouse, X } from 'lucide-react'
import { Link, NavLink } from 'react-router'
import { ROUTES } from '../../constants'
import { useAuth } from '../../context/AuthContext.jsx'
import { cn } from '../../utils/cn'
import Avatar from '../ui/Avatar.jsx'
import Logo from '../ui/Logo.jsx'

const NAV = [
  { to: ROUTES.app, label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: ROUTES.chat, label: 'Chat', icon: MessageSquare },
  { to: ROUTES.procurement, label: 'Procurement', icon: ShoppingCart },
  { to: ROUTES.seller, label: 'Seller', icon: Warehouse },
  { to: ROUTES.runs, label: 'Plan history', icon: History },
  { to: ROUTES.profile, label: 'Business profile', icon: Store },
]

export default function Sidebar({ onClose }) {
  const { user, profile, logout } = useAuth()

  return (
    <div className="flex h-full flex-col bg-white">
      <div className="flex h-16 items-center justify-between px-5">
        <Link to={ROUTES.app} onClick={onClose}>
          <Logo />
        </Link>
        {onClose && (
          <button type="button" onClick={onClose} className="rounded-md p-1.5 text-zinc-500 hover:bg-zinc-100 lg:hidden" aria-label="Close menu">
            <X className="h-5 w-5" />
          </button>
        )}
      </div>

      {profile?.business_name && (
        <div className="mx-3 mb-4 rounded-xl border border-zinc-200 bg-zinc-50 px-3 py-2.5">
          <p className="truncate text-sm font-semibold text-zinc-900">{profile.business_name}</p>
          <p className="truncate text-xs text-zinc-500 capitalize">
            {[profile.business_type, profile.city].filter(Boolean).join(' · ')}
          </p>
        </div>
      )}

      <nav className="flex-1 space-y-0.5 px-3">
        {NAV.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={onClose}
            className={({ isActive }) =>
              cn(
                'flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
                isActive ? 'bg-brand-50 text-brand-800' : 'text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900',
              )
            }
          >
            {({ isActive }) => (
              <>
                <Icon className={cn('h-4 w-4', isActive ? 'text-brand-600' : 'text-zinc-400')} />
                {label}
              </>
            )}
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-zinc-100 p-3">
        <div className="flex items-center gap-3 rounded-lg px-2 py-2">
          <Avatar name={profile?.owner_name || user?.email} />
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-zinc-900">{profile?.owner_name || 'Owner'}</p>
            <p className="truncate text-xs text-zinc-500">{user?.email}</p>
          </div>
          <button
            type="button"
            onClick={logout}
            className="rounded-md p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
            aria-label="Sign out"
            title="Sign out"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  )
}
