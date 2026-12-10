// Administrator use cases: departments and organizations, roles and permissions, system activity.
import { Fragment, type FormEvent } from 'react'
import {
  Badge, Empty, Feedback, Heading, Loading, Stat, Table, card, cell, field, mainButton, panel, request, smallButton, dangerButton,
  text, useAction, useData, when, type FeatureProps,
} from './shared'

type Member = { userId: number; name: string; email: string; memberRole: string; isActive: boolean }
type Organization = { id: number; type: string; name: string; location: string | null; contactEmail: string | null; status: string; listings: number; members: Member[] }
type Role = { id: number; name: string; users: number; permissionIds: number[] }
type Permission = { id: number; code: string; description: string }
type DirectoryUser = { id: number; firstName: string; lastName: string; email: string; role: string }
type Activity = {
  counts: Record<string, number>
  feed: { at: string; kind: string; summary: string }[]
  audit: { id: number; action: string; justification: string; createdAt: string; actor: string; target: string | null }[]
}

export const adminApi = {
  organizations: (token: string, signal?: AbortSignal) => request<{ organizations: Organization[] }>('/admin/organizations/', { token, signal }),
  createOrganization: (token: string, body: Record<string, string>) => request<{ id: number }>('/admin/organizations/', { token, method: 'POST', body }),
  updateOrganization: (token: string, id: number, body: Record<string, string>) => request<{ id: number }>(`/admin/organizations/${id}/`, { token, method: 'PATCH', body }),
  addMember: (token: string, id: number, body: Record<string, string>) => request<{ userId: number }>(`/admin/organizations/${id}/members/`, { token, method: 'POST', body }),
  setMember: (token: string, id: number, userId: number, isActive: boolean) =>
    request<{ isActive: boolean }>(`/admin/organizations/${id}/members/${userId}/`, { token, method: 'PATCH', body: { is_active: isActive } }),
  roles: (token: string, signal?: AbortSignal) => request<{ roles: Role[]; permissions: Permission[] }>('/admin/roles/', { token, signal }),
  setPermission: (token: string, roleId: number, permissionId: number, granted: boolean) =>
    request<{ granted: boolean }>(`/admin/roles/${roleId}/`, { token, method: 'PATCH', body: { permission_id: permissionId, granted } }),
  users: (token: string, signal?: AbortSignal) => request<{ users: DirectoryUser[] }>('/users/', { token, signal }),
  setRole: (token: string, userId: number, role: string, justification: string) =>
    request<{ role: string }>(`/users/${userId}/role/`, { token, method: 'PATCH', body: { role, justification } }),
  activity: (token: string, signal?: AbortSignal) => request<Activity>('/admin/activity-feed/', { token, signal }),
}

/** Manage Departments and Student Organizations. */
export function OrganizationsAdminPanel({ token }: FeatureProps) {
  const { data, error, reload } = useData((signal) => adminApi.organizations(token, signal), [token])
  const { feedback, busy, run } = useAction(reload)
  if (!data) return <Loading error={error} />

  function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const formElement = event.currentTarget
    const form = new FormData(formElement)
    void run(() => adminApi.createOrganization(token, {
      organization_type: text(form, 'organization_type'), name: text(form, 'name'),
      location: text(form, 'location'), contact_email: text(form, 'contact_email'),
    }), `${text(form, 'name')} created.`).then((ok) => { if (ok) formElement.reset() })
  }

  return (
    <>
      <Heading eyebrow="Administration" title="Departments & organizations" description="Add departments and student organizations, approve or deactivate them, and choose who represents them." />
      <Feedback value={feedback} />
      <form onSubmit={create} className={`${panel} grid gap-3 sm:grid-cols-2`}>
        <h3 className="font-bold text-slate-900 sm:col-span-2">Add a department or organization</h3>
        <label className="block text-sm">Type<select name="organization_type" className={field}><option>Department</option><option>Student Organization</option></select></label>
        <label className="block text-sm">Name<input name="name" required maxLength={150} className={field} /></label>
        <label className="block text-sm">Location<input name="location" maxLength={150} className={field} /></label>
        <label className="block text-sm">Contact email<input name="contact_email" type="email" className={field} /></label>
        <div><button disabled={busy} className={mainButton}>Add</button></div>
      </form>
      <div className="grid gap-4 lg:grid-cols-2">
        {data.organizations.map((organization) => (
          <article key={organization.id} className={card}>
            <div className="flex flex-wrap items-center justify-between gap-2"><span className="text-xs font-semibold uppercase tracking-wide text-slate-400">{organization.type}</span><Badge status={organization.status} /></div>
            <h3 className="mt-2 font-bold text-slate-900">{organization.name}</h3>
            <p className="text-sm text-slate-500">{organization.location ?? 'No location'} · {organization.contactEmail ?? 'No contact email'} · {organization.listings} listings</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {organization.status !== 'Approved' && <button type="button" disabled={busy} className={smallButton} onClick={() => void run(() => adminApi.updateOrganization(token, organization.id, { status: 'Approved' }), `${organization.name} approved.`)}>Approve</button>}
              {organization.status !== 'Inactive' && <button type="button" disabled={busy} className={dangerButton} onClick={() => void run(() => adminApi.updateOrganization(token, organization.id, { status: 'Inactive' }), `${organization.name} deactivated.`)}>Deactivate</button>}
            </div>
            <h4 className="mt-4 border-t border-stone-100 pt-3 text-xs font-bold uppercase tracking-wide text-slate-500">Representatives</h4>
            {organization.members.length ? (
              <ul className="mt-2 space-y-2 text-sm">
                {organization.members.map((member) => (
                  <li key={member.userId} className="flex flex-wrap items-center justify-between gap-2">
                    <span className={member.isActive ? 'text-slate-700' : 'text-slate-400 line-through'}>{member.name} · {member.memberRole}</span>
                    <button type="button" disabled={busy} className={member.isActive ? dangerButton : smallButton}
                      onClick={() => void run(() => adminApi.setMember(token, organization.id, member.userId, !member.isActive), `${member.name} ${member.isActive ? 'removed' : 'restored'}.`)}>
                      {member.isActive ? 'Remove' : 'Restore'}
                    </button>
                  </li>
                ))}
              </ul>
            ) : <p className="mt-2 text-sm text-slate-500">No representatives yet.</p>}
            <form className="mt-3 flex gap-2" onSubmit={(event) => {
              event.preventDefault()
              const formElement = event.currentTarget
              const email = text(new FormData(formElement), 'email')
              void run(() => adminApi.addMember(token, organization.id, { email }), `${email} can now act for ${organization.name}.`).then((ok) => { if (ok) formElement.reset() })
            }}>
              <input name="email" type="email" required aria-label={`Representative email for ${organization.name}`} placeholder="representative@famu.edu" className={`${field} mt-0`} />
              <button disabled={busy} className={smallButton}>Add</button>
            </form>
          </article>
        ))}
      </div>
    </>
  )
}

/** Manage Roles and Permissions. */
export function RolesPanel({ token }: FeatureProps) {
  const { data, error, reload } = useData(async (signal) => {
    const [roles, users] = await Promise.all([adminApi.roles(token, signal), adminApi.users(token, signal)])
    return { ...roles, users: users.users }
  }, [token])
  const { feedback, busy, run } = useAction(reload)
  if (!data) return <Loading error={error} />
  return (
    <>
      <Heading eyebrow="Administration" title="Roles & permissions" description="Choose what each role may do and assign roles to accounts. Role changes are written to the audit log." />
      <Feedback value={feedback} />
      <form className={`${panel} grid gap-3 sm:grid-cols-4 sm:items-end`} onSubmit={(event) => {
        event.preventDefault()
        const form = new FormData(event.currentTarget)
        const user = data.users.find((candidate) => candidate.id === Number(form.get('user_id')))
        void run(() => adminApi.setRole(token, Number(form.get('user_id')), text(form, 'role'), text(form, 'justification')),
          `${user ? `${user.firstName} ${user.lastName}` : 'Account'} is now a ${text(form, 'role')}.`)
      }}>
        <label className="block text-sm">Account<select name="user_id" className={field}>{data.users.map((user) => <option key={user.id} value={user.id}>{user.firstName} {user.lastName} ({user.role})</option>)}</select></label>
        <label className="block text-sm">New role<select name="role" className={field}>{data.roles.map((role) => <option key={role.id}>{role.name}</option>)}</select></label>
        <label className="block text-sm">Justification<input name="justification" required maxLength={2000} className={field} /></label>
        <div><button disabled={busy} className={mainButton}>Change role</button></div>
      </form>
      <Table head={['Permission', ...data.roles.map((role) => `${role.name} (${role.users})`)]}>
        {data.permissions.map((permission) => (
          <tr key={permission.id}>
            <td className={cell}><span className="font-medium text-slate-900">{permission.code}</span><span className="block text-xs">{permission.description}</span></td>
            {data.roles.map((role) => {
              const granted = role.permissionIds.includes(permission.id)
              return (
                <Fragment key={role.id}>
                  <td className={`${cell} text-center`}>
                    <input type="checkbox" checked={granted} disabled={busy || (role.name === 'Administrator' && granted)}
                      aria-label={`${role.name}: ${permission.code}`}
                      onChange={() => void run(() => adminApi.setPermission(token, role.id, permission.id, !granted), `${permission.code} ${granted ? 'removed from' : 'granted to'} ${role.name}.`)} />
                  </td>
                </Fragment>
              )
            })}
          </tr>
        ))}
      </Table>
    </>
  )
}

/** Monitor System Activity. */
export function SystemActivityPanel({ token }: FeatureProps) {
  const { data, error } = useData((signal) => adminApi.activity(token, signal), [token])
  if (!data) return <Loading error={error} />
  const labels: Record<string, string> = {
    newAccounts: 'New accounts', newListings: 'New listings', newReservations: 'New reservations',
    completedExchanges: 'Completed exchanges', newReports: 'New reports', escalatedCases: 'Escalated cases',
  }
  return (
    <>
      <Heading eyebrow="Administration" title="System activity" description="What happened across Rattler Resource Rescue in the last seven days, newest first." />
      <div className="mb-7 grid gap-4 sm:grid-cols-3 xl:grid-cols-6">
        {Object.entries(data.counts).map(([key, value]) => <Stat key={key} label={labels[key] ?? key} value={value} />)}
      </div>
      <h3 className="mb-3 text-lg font-bold text-slate-900">Recent activity</h3>
      {data.feed.length ? (
        <Table head={['When', 'Type', 'What happened']}>
          {data.feed.map((row, index) => <tr key={index}><td className={`${cell} whitespace-nowrap`}>{when(row.at)}</td><td className={cell}><Badge status={row.kind} /></td><td className={`${cell} text-slate-800`}>{row.summary}</td></tr>)}
        </Table>
      ) : <Empty>No activity yet.</Empty>}
      <h3 className="mb-3 mt-8 text-lg font-bold text-slate-900">Administrator audit log</h3>
      {data.audit.length ? (
        <Table head={['When', 'Administrator', 'Account', 'Change', 'Justification']}>
          {data.audit.map((row) => <tr key={row.id}><td className={`${cell} whitespace-nowrap`}>{when(row.createdAt)}</td><td className={cell}>{row.actor}</td><td className={cell}>{row.target ?? '—'}</td><td className={cell}>{row.action}</td><td className={cell}>{row.justification}</td></tr>)}
        </Table>
      ) : <Empty>No administrator changes recorded.</Empty>}
    </>
  )
}
