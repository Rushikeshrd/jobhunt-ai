import { BriefcaseBusiness, ClipboardList, FileText, LayoutDashboard, Mail, Settings, Users } from 'lucide-react'
import { NavLink, Outlet } from 'react-router-dom'

const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/jobs', label: 'All Jobs', icon: BriefcaseBusiness },
  { to: '/resumes', label: 'My Resumes', icon: FileText },
  { to: '/applications', label: 'Applications', icon: ClipboardList },
  { to: '/contacts', label: 'Contacts', icon: Users },
  { to: '/outreach', label: 'Outreach History', icon: Mail },
  { to: '/settings', label: 'Settings', icon: Settings },
]

const linkClass = ({ isActive }) =>
  `flex shrink-0 items-center gap-2.5 rounded-md px-3 py-2 text-sm ${
    isActive ? 'bg-blue-50 font-medium text-blue-800' : 'text-neutral-600 hover:bg-neutral-100 hover:text-neutral-900'
  }`

export default function AppLayout() {
  return (
    <div className="min-h-screen md:flex">
      <aside className="border-b border-neutral-200 bg-white md:sticky md:top-0 md:h-screen md:w-56 md:shrink-0 md:border-r md:border-b-0">
        <div className="px-5 pt-4 pb-2 font-semibold md:pt-6 md:pb-4">JobHunt AI</div>
        <nav aria-label="Main" className="flex gap-1 overflow-x-auto px-2 pb-2 md:flex-col">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} end={to === '/'} className={linkClass}>
              <Icon size={17} aria-hidden="true" />
              {label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="mx-auto w-full max-w-6xl min-w-0 px-4 py-6 md:px-8 md:py-8">
        <Outlet />
      </main>
    </div>
  )
}
