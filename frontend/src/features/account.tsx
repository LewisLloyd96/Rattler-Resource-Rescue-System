// All-role use cases: Account Registration, Profile Management, Notifications, Search System Information.
import { useEffect, useState, type FormEvent } from 'react'
import { Bell, Search } from 'lucide-react'
import {
  Badge, Empty, Feedback, Heading, Loading, Table, card, cell, field, mainButton, panel, request, smallButton,
  text, useAction, useData, when, type FeatureProps,
} from './shared'

type Profile = {
  id: number; firstName: string; lastName: string; email: string; role: string; status: string
  emailVerifiedAt: string | null; createdAt: string
  organizations: { id: number; name: string; type: string; memberRole: string; status: string }[]
}
type Notification = { id: number; type: string; message: string; isRead: boolean; createdAt: string }
type SearchResults = {
  items: { id: number; title: string; category: string; owner: string; location: string }[]
  events: { id: number; title: string; type: string; status: string; location: string; organization: string; startAt: string }[]
  organizations: { id: number; name: string; type: string; location: string | null; contactEmail: string | null }[]
  categories: { id: number; name: string; description: string | null; rules: string | null }[]
  users?: { id: number; name: string; email: string; role: string; status: string }[]
}

export const accountApi = {
  register: (body: Record<string, string>) =>
    request<{ id: number; email: string; verificationToken: string }>('/auth/register/', { method: 'POST', body }),
  verify: (token: string) => request<{ verified: boolean }>('/auth/verify-email/', { method: 'POST', body: { token } }),
  profile: (token: string, signal?: AbortSignal) => request<{ profile: Profile }>('/profile/', { token, signal }),
  updateProfile: (token: string, body: { first_name: string; last_name: string }) =>
    request<{ profile: Profile }>('/profile/', { token, method: 'PATCH', body }),
  changePassword: (token: string, body: { current_password: string; new_password: string }) =>
    request<{ changed: boolean }>('/profile/', { token, method: 'POST', body }),
  notifications: (token: string, signal?: AbortSignal) =>
    request<{ notifications: Notification[]; unread: number }>('/notifications/', { token, signal }),
  markRead: (token: string, ids: number[] | 'all') =>
    request<{ updated: number }>('/notifications/', { token, method: 'PATCH', body: { ids } }),
  search: (token: string, q: string, signal?: AbortSignal) =>
    request<{ results: SearchResults }>(`/search/?q=${encodeURIComponent(q)}`, { token, signal }),
}

/** Account Registration (shown on the sign-in page). */
export function RegisterForm({ onRegistered }: { onRegistered: (email: string) => void }) {
  const { feedback, busy, run, setFeedback } = useAction()
  const [pending, setPending] = useState<{ email: string; token: string } | null>(null)

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    if (text(form, 'password') !== text(form, 'confirm')) {
      setFeedback({ kind: 'error', message: 'The passwords do not match.' })
      return
    }
    void run(async () => {
      const result = await accountApi.register({
        first_name: text(form, 'first_name'), last_name: text(form, 'last_name'),
        email: text(form, 'email'), password: String(form.get('password') ?? ''),
      })
      setPending({ email: result.email, token: result.verificationToken })
    }, 'Account created. Check your campus email for the verification link.')
  }

  if (pending) {
    return (
      <div className="space-y-4">
        <Feedback value={feedback} />
        <p className="text-sm text-slate-600">We sent a verification link to <strong>{pending.email}</strong>. In this local demo the link is shown here instead of being emailed.</p>
        <button type="button" disabled={busy} className={mainButton} onClick={() => void run(async () => {
          await accountApi.verify(pending.token)
          onRegistered(pending.email)
        }, 'Email verified.')}>Open verification link</button>
      </div>
    )
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <Feedback value={feedback} />
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block text-sm font-medium text-slate-700">First name<input name="first_name" required maxLength={80} className={field} /></label>
        <label className="block text-sm font-medium text-slate-700">Last name<input name="last_name" required maxLength={80} className={field} /></label>
      </div>
      <label className="block text-sm font-medium text-slate-700">FAMU email<input name="email" type="email" required placeholder="you@famu.edu" className={field} /></label>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block text-sm font-medium text-slate-700">Password<input name="password" type="password" required minLength={8} autoComplete="new-password" className={field} /></label>
        <label className="block text-sm font-medium text-slate-700">Confirm password<input name="confirm" type="password" required minLength={8} autoComplete="new-password" className={field} /></label>
      </div>
      <p className="text-xs text-slate-500">Use at least 8 characters with letters and numbers. New accounts start as Campus Users.</p>
      <button type="submit" disabled={busy} className={`w-full ${mainButton}`}>{busy ? 'Creating account…' : 'Create account'}</button>
    </form>
  )
}

/** Profile Management. */
export function ProfilePanel({ token, onNameChange }: FeatureProps & { onNameChange?: (first: string, last: string) => void }) {
  const { data, error, reload } = useData((signal) => accountApi.profile(token, signal), [token])
  const profileAction = useAction(reload)
  const passwordAction = useAction()
  if (!data) return <Loading error={error} />
  const profile = data.profile
  return (
    <>
      <Heading eyebrow="Your account" title="My profile" description="Keep your name and password up to date." />
      <div className="mb-6 grid gap-4 sm:grid-cols-3">
        <div className={card}><p className="text-xs text-slate-500">Email</p><p className="mt-1 font-semibold text-slate-900">{profile.email}</p></div>
        <div className={card}><p className="text-xs text-slate-500">Role</p><p className="mt-1 font-semibold text-slate-900">{profile.role}</p></div>
        <div className={card}><p className="text-xs text-slate-500">Campus email</p><p className="mt-1"><Badge status={profile.emailVerifiedAt ? 'Verified' : 'Not verified'} /></p></div>
      </div>
      {profile.organizations.length > 0 && (
        <p className="mb-6 text-sm text-slate-600">Representative for: {profile.organizations.map((org) => `${org.name} (${org.memberRole})`).join(', ')}</p>
      )}
      <div className="grid gap-6 lg:grid-cols-2">
        <form className={panel} onSubmit={(event) => {
          event.preventDefault()
          const form = new FormData(event.currentTarget)
          const first = text(form, 'first_name')
          const last = text(form, 'last_name')
          void profileAction.run(() => accountApi.updateProfile(token, { first_name: first, last_name: last }), 'Profile saved.')
            .then((ok) => { if (ok) onNameChange?.(first, last) })
        }}>
          <h3 className="font-bold text-slate-900">Personal details</h3>
          <Feedback value={profileAction.feedback} />
          <label className="block text-sm">First name<input name="first_name" defaultValue={profile.firstName} required maxLength={80} className={field} /></label>
          <label className="block text-sm">Last name<input name="last_name" defaultValue={profile.lastName} required maxLength={80} className={field} /></label>
          <p className="text-xs text-slate-500">Member since {when(profile.createdAt)}</p>
          <button disabled={profileAction.busy} className={mainButton}>Save profile</button>
        </form>
        <form className={panel} onSubmit={(event) => {
          event.preventDefault()
          const formElement = event.currentTarget
          const form = new FormData(formElement)
          if (text(form, 'new_password') !== text(form, 'confirm')) {
            passwordAction.setFeedback({ kind: 'error', message: 'The new passwords do not match.' })
            return
          }
          void passwordAction.run(() => accountApi.changePassword(token, {
            current_password: String(form.get('current_password') ?? ''), new_password: String(form.get('new_password') ?? ''),
          }), 'Password changed.').then((ok) => { if (ok) formElement.reset() })
        }}>
          <h3 className="font-bold text-slate-900">Change password</h3>
          <Feedback value={passwordAction.feedback} />
          <label className="block text-sm">Current password<input name="current_password" type="password" required autoComplete="current-password" className={field} /></label>
          <label className="block text-sm">New password<input name="new_password" type="password" required minLength={8} autoComplete="new-password" className={field} /></label>
          <label className="block text-sm">Confirm new password<input name="confirm" type="password" required minLength={8} autoComplete="new-password" className={field} /></label>
          <button disabled={passwordAction.busy} className={mainButton}>Change password</button>
        </form>
      </div>
    </>
  )
}

/** Notifications list. */
export function NotificationsPanel({ token, onChange }: FeatureProps & { onChange?: () => void }) {
  const { data, error, reload } = useData((signal) => accountApi.notifications(token, signal), [token])
  const { feedback, busy, run } = useAction(() => { reload(); onChange?.() })
  if (!data) return <Loading error={error} />
  return (
    <>
      <Heading eyebrow="Stay informed" title="Notifications" description="Reservation, exchange, event and account updates." />
      <Feedback value={feedback} />
      <div className="mb-4 flex items-center justify-between">
        <p className="text-sm text-slate-500">{data.unread} unread</p>
        <button type="button" disabled={busy || data.unread === 0} className={smallButton} onClick={() => void run(() => accountApi.markRead(token, 'all'), 'All notifications marked as read.')}>Mark all as read</button>
      </div>
      {data.notifications.length ? (
        <div className="space-y-3">
          {data.notifications.map((item) => (
            <article key={item.id} className={`${card} ${item.isRead ? '' : 'border-l-4 border-l-rattler-orange'}`}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-sm font-semibold text-slate-900">{item.type}</span>
                <span className="text-xs text-slate-400">{when(item.createdAt)}</span>
              </div>
              <p className="mt-2 text-sm text-slate-700">{item.message}</p>
              {!item.isRead && <button type="button" disabled={busy} className={`mt-3 ${smallButton}`} onClick={() => void run(() => accountApi.markRead(token, [item.id]), 'Notification marked as read.')}>Mark as read</button>}
            </article>
          ))}
        </div>
      ) : <Empty>You have no notifications yet.</Empty>}
    </>
  )
}

/** Header bell with the unread count. */
export function NotificationBell({ token, refreshKey, onOpen }: FeatureProps & { refreshKey: number; onOpen: () => void }) {
  const [unread, setUnread] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    accountApi.notifications(token, controller.signal)
      .then((result) => setUnread(result.unread))
      .catch(() => undefined)
    return () => controller.abort()
  }, [token, refreshKey])
  return (
    <button type="button" onClick={onOpen} aria-label={`Notifications, ${unread} unread`} className="relative rounded-full p-2 text-slate-600 hover:bg-stone-100">
      <Bell size={18} aria-hidden />
      {unread > 0 && <span className="absolute -right-0.5 -top-0.5 min-w-4 rounded-full bg-rattler-orange px-1 text-[10px] font-bold leading-4 text-white">{unread}</span>}
    </button>
  )
}

/** Search System Information. */
export function SearchPanel({ token }: FeatureProps) {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<SearchResults | null>(null)
  const { feedback, busy, run } = useAction()

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void run(async () => setResults((await accountApi.search(token, query)).results), `Search results for “${query}”.`)
  }

  const total = results ? Object.values(results).reduce((sum, rows) => sum + (rows?.length ?? 0), 0) : 0
  return (
    <>
      <Heading eyebrow="Find anything" title="Search" description="Search available items, collection events, departments, student organizations and categories." />
      <form onSubmit={submit} className="mb-6 flex gap-3">
        <label className="flex flex-1 items-center gap-2 rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-slate-400 shadow-sm">
          <Search size={17} aria-hidden />
          <input aria-label="Search the system" value={query} onChange={(event) => setQuery(event.target.value)} minLength={2} required placeholder="Try “library”, “drive” or “textbook”" className="w-full bg-transparent text-sm text-slate-800 outline-none" />
        </label>
        <button disabled={busy} className={mainButton}>Search</button>
      </form>
      <Feedback value={feedback} />
      {results && (total === 0 ? <Empty>Nothing matched your search.</Empty> : (
        <div className="space-y-6">
          {results.items.length > 0 && <section><h3 className="mb-2 font-bold text-slate-900">Available items</h3>
            <Table head={['Item', 'Category', 'Shared by', 'Pickup']}>{results.items.map((row) => <tr key={row.id}><td className={`${cell} font-medium text-slate-900`}>{row.title}</td><td className={cell}>{row.category}</td><td className={cell}>{row.owner}</td><td className={cell}>{row.location}</td></tr>)}</Table></section>}
          {results.events.length > 0 && <section><h3 className="mb-2 font-bold text-slate-900">Drives & giveaways</h3>
            <Table head={['Event', 'Type', 'Host', 'Location', 'Status']}>{results.events.map((row) => <tr key={row.id}><td className={`${cell} font-medium text-slate-900`}>{row.title}</td><td className={cell}>{row.type}</td><td className={cell}>{row.organization}</td><td className={cell}>{row.location}</td><td className={cell}><Badge status={row.status} /></td></tr>)}</Table></section>}
          {results.organizations.length > 0 && <section><h3 className="mb-2 font-bold text-slate-900">Departments & organizations</h3>
            <Table head={['Name', 'Type', 'Location', 'Contact']}>{results.organizations.map((row) => <tr key={row.id}><td className={`${cell} font-medium text-slate-900`}>{row.name}</td><td className={cell}>{row.type}</td><td className={cell}>{row.location ?? '—'}</td><td className={cell}>{row.contactEmail ?? '—'}</td></tr>)}</Table></section>}
          {results.categories.length > 0 && <section><h3 className="mb-2 font-bold text-slate-900">Categories</h3>
            <Table head={['Category', 'Description', 'Rules']}>{results.categories.map((row) => <tr key={row.id}><td className={`${cell} font-medium text-slate-900`}>{row.name}</td><td className={cell}>{row.description ?? '—'}</td><td className={cell}>{row.rules ?? '—'}</td></tr>)}</Table></section>}
          {results.users && results.users.length > 0 && <section><h3 className="mb-2 font-bold text-slate-900">Accounts</h3>
            <Table head={['Name', 'Email', 'Role', 'Status']}>{results.users.map((row) => <tr key={row.id}><td className={`${cell} font-medium text-slate-900`}>{row.name}</td><td className={cell}>{row.email}</td><td className={cell}>{row.role}</td><td className={cell}><Badge status={row.status} /></td></tr>)}</Table></section>}
        </div>
      ))}
    </>
  )
}
