import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import {
  CheckCircle2,
  HelpCircle,
  History,
  Home,
  LogOut,
  ShieldCheck,
  User,
} from 'lucide-react'
import { useAuth } from '../../context/AuthContext'

const STUDENT_NAV = [
  { to: '/student', label: 'Home', icon: Home, end: true },
  { to: '/student/mark', label: 'Mark Attendance', icon: CheckCircle2 },
  { to: '/student/history', label: 'Attendance History', icon: History },
  { to: '/student/profile', label: 'Profile', icon: User },
  { to: '/student/help', label: 'Help', icon: HelpCircle },
]

export function StudentShell() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  const handleLogout = async () => {
    await logout()
    navigate('/login')
  }

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col pb-16 sm:pb-0">
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white px-4 py-3">
        <div className="mx-auto max-w-4xl flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-white">
              <ShieldCheck className="h-4 w-4" />
            </div>
            <div>
              <p className="text-sm font-bold text-slate-900">SmartFace Attend – BVRIT</p>
              <p className="text-[11px] text-slate-500">{user?.email}</p>
            </div>
          </div>

          <nav className="hidden sm:flex items-center gap-1">
            {STUDENT_NAV.map((item) => {
              const Icon = item.icon
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) =>
                    `inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium ${
                      isActive ? 'bg-blue-50 text-blue-700' : 'text-slate-600 hover:bg-slate-100'
                    }`
                  }
                >
                  <Icon className="h-3.5 w-3.5" />
                  {item.label}
                </NavLink>
              )
            })}
          </nav>

          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign out
          </button>
        </div>
      </header>

      <main className="flex-1 mx-auto w-full max-w-4xl p-4 sm:p-6">
        <Outlet />
      </main>

      {/* Mobile Bottom Nav */}
      <nav className="fixed bottom-0 inset-x-0 z-30 grid grid-cols-5 border-t border-slate-200 bg-white sm:hidden">
        {STUDENT_NAV.map((item) => {
          const Icon = item.icon
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                `flex flex-col items-center justify-center py-2 text-[10px] font-medium ${
                  isActive ? 'text-blue-600' : 'text-slate-500'
                }`
              }
            >
              <Icon className="h-4 w-4 mb-0.5" />
              <span className="truncate max-w-full px-1">{item.label.split(' ')[0]}</span>
            </NavLink>
          )
        })}
      </nav>
    </div>
  )
}
