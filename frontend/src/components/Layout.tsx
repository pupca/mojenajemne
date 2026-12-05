import { NavLink, Outlet } from 'react-router'
import { useSession } from '../session'

export function Logo() {
  return (
    <span className="flex items-center gap-2 font-display text-xl font-extrabold">
      <svg aria-hidden="true" viewBox="0 0 32 32" className="size-7">
        <path
          d="M4 15 16 5l12 10v12a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1z"
          fill="none"
          stroke="var(--accent-foreground)"
          strokeWidth="3"
          strokeLinejoin="round"
        />
      </svg>
      Moje nájemné
    </span>
  )
}

export function Layout() {
  const { me, organization, logout } = useSession()
  return (
    <div className="min-h-screen md:grid md:grid-cols-[240px_1fr]">
      <aside className="border-b border-border bg-background p-4 md:min-h-screen md:border-r md:border-b-0 md:p-6">
        <div className="flex items-center justify-between md:block">
          <Logo />
          <button className="text-sm text-primary underline md:hidden" onClick={logout}>
            Odhlásit
          </button>
        </div>
        <nav aria-label="Hlavní navigace" className="mt-4 flex gap-2 md:mt-8 md:flex-col">
          <NavLink
            to="/smlouvy"
            className={({ isActive }) =>
              `rounded-[8px] px-3 py-2 font-medium ${isActive ? 'bg-success-bg text-primary' : 'hover:bg-surface'}`
            }
          >
            Smlouvy
          </NavLink>
          <a className="rounded-[8px] px-3 py-2 font-medium hover:bg-surface" href="/admin/">
            Správa dat
          </a>
        </nav>
        <div className="mt-8 hidden text-sm text-muted-foreground md:block">
          <p className="font-medium text-foreground">{organization?.name}</p>
          <p>{me?.name}</p>
          <button className="mt-2 text-primary underline" onClick={logout}>
            Odhlásit
          </button>
        </div>
      </aside>
      <main className="mx-auto w-full max-w-5xl p-4 sm:p-8">
        <Outlet />
      </main>
    </div>
  )
}
