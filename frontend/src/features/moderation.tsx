// Community Moderator use cases: reported users, drive reports, moderation cases,
// warnings and temporary restrictions, and escalation.
import { useState } from 'react'
import {
  Badge, Empty, Feedback, Heading, Loading, card, field, mainButton, request, smallButton, text, useAction, useData, when,
  type FeatureProps,
} from './shared'

type QueueReport = {
  id: number; reason: string; target: string; status: string; reporter: string; details: string | null; date: string
  caseId: number | null; caseStatus: string | null; decision: string | null
  reportedUser: string | null; reportedUserEmail: string | null; reportedUserStatus: string | null; reportedUserReportCount: number
  eventId: number | null; eventStatus: string | null; eventOrganization: string | null
}
type CaseAction = { actionType: string; reason: string; restrictionEndsAt: string | null; createdAt: string; performedBy: string }
type ModerationCase = {
  id: number; status: string; findings: string | null; resolution: string | null; escalatedAt: string | null
  reportId: number; reason: string; details: string | null; reportStatus: string; reportedAt: string; reporter: string
  assignedTo: string | null; escalatedTo: string | null; target: string; reportedUserId: number | null
  reportedUser: string | null; reportedUserStatus: string | null; reportedUserRole: string | null
  itemId: number | null; itemStatus: string | null; actionCount: number; actions: CaseAction[]
}

const RESTRICTIONS = ['Reservation Restriction', 'Listing Restriction', 'Messaging Restriction']

export const moderationApi = {
  reports: (token: string, type: string, signal?: AbortSignal) =>
    request<{ reports: QueueReport[] }>(`/reports/?status=all&type=${encodeURIComponent(type)}`, { token, signal }),
  cases: (token: string, view: string, signal?: AbortSignal) =>
    request<{ cases: ModerationCase[] }>(`/moderation/cases/?status=${view}`, { token, signal }),
  openCase: (token: string, reportId: number) =>
    request<{ id: number }>('/moderation/cases/', { token, method: 'POST', body: { report_id: reportId } }),
  updateCase: (token: string, caseId: number, body: Record<string, string | boolean>) =>
    request<{ status: string }>(`/moderation/cases/${caseId}/`, { token, method: 'PATCH', body }),
  escalate: (token: string, caseId: number, reason: string) =>
    request<{ status: string }>(`/moderation/cases/${caseId}/escalate/`, { token, method: 'POST', body: { reason } }),
  act: (token: string, caseId: number, body: Record<string, string | number>) =>
    request<{ id: number }>(`/moderation/cases/${caseId}/actions/`, { token, method: 'POST', body }),
}

/** Review Reported Users and Review Collection Drive Reports. */
export function ReportListPanel({ token, type, onOpenCases }: FeatureProps & { type: 'Account' | 'Collection drive'; onOpenCases: () => void }) {
  const { data, error, reload } = useData((signal) => moderationApi.reports(token, type, signal), [token, type])
  const { feedback, busy, run } = useAction(reload)
  if (!data) return <Loading error={error} />
  const users = type === 'Account'
  return (
    <>
      <Heading eyebrow="Community safety" title={users ? 'Reported users' : 'Collection drive reports'}
        description={users ? 'Reports that name a member, with their account status and how often they have been reported.' : 'Reports about collection drives and giveaways and the organizations hosting them.'} />
      <Feedback value={feedback} />
      {feedback?.kind === 'success' && <button type="button" className={`mb-5 ${smallButton}`} onClick={onOpenCases}>Go to moderation cases</button>}
      {data.reports.length ? (
        <div className="space-y-3">
          {data.reports.map((report) => (
            <article key={report.id} className={card}>
              <div className="flex flex-wrap items-center gap-2"><span className="text-xs font-semibold uppercase tracking-wide text-slate-400">Report #{report.id}</span><Badge status={report.status} />{report.caseStatus && <span className="text-xs text-slate-500">Case: {report.caseStatus}</span>}</div>
              <h3 className="mt-2 font-bold text-slate-900">{report.reason}: {report.target}</h3>
              {report.details && <p className="mt-1 text-sm text-slate-600">{report.details}</p>}
              {users && report.reportedUser && (
                <p className="mt-2 text-sm text-slate-700">Member: <strong>{report.reportedUser}</strong> ({report.reportedUserEmail}) · account <Badge status={report.reportedUserStatus ?? 'Unknown'} /> · reported {report.reportedUserReportCount} time{report.reportedUserReportCount === 1 ? '' : 's'}</p>
              )}
              {!users && <p className="mt-2 text-sm text-slate-700">Hosted by {report.eventOrganization ?? '—'} · event <Badge status={report.eventStatus ?? 'Unknown'} /></p>}
              {report.decision && <p className="mt-2 text-sm text-slate-700">Decision: {report.decision}</p>}
              <p className="mt-2 text-xs text-slate-500">Reported by {report.reporter} on {report.date}</p>
              {!report.caseId && ['Open', 'Under Review'].includes(report.status) && (
                <button type="button" disabled={busy} className={`mt-3 ${smallButton}`} onClick={() => void run(() => moderationApi.openCase(token, report.id), `Case opened for report #${report.id}.`)}>Open moderation case</button>
              )}
            </article>
          ))}
        </div>
      ) : <Empty>No reports of this kind.</Empty>}
    </>
  )
}

/** Manage Moderation Cases, Warn or Temporarily Restrict Users, Escalate Serious Issues. */
export function ModerationCasesPanel({ token, administrator = false }: FeatureProps & { administrator?: boolean }) {
  const [view, setView] = useState(administrator ? 'escalated' : 'open')
  const { data, error, reload } = useData((signal) => moderationApi.cases(token, view, signal), [token, view])
  const { feedback, busy, run } = useAction(reload)
  if (!data) return <Loading error={error} />

  return (
    <>
      <Heading eyebrow="Community safety" title={administrator ? 'Escalated cases' : 'Moderation cases'}
        description={administrator ? 'Serious issues moderators escalated to an administrator. Record the outcome to close each case.' : 'Investigate reports, record findings, warn or restrict members, and escalate serious issues.'} />
      <Feedback value={feedback} />
      <label className="mb-4 flex items-center gap-2 text-sm text-slate-700">Show
        <select value={view} onChange={(event) => setView(event.target.value)} className="rounded-lg border border-stone-300 bg-white px-2 py-1.5">
          <option value="open">Open cases</option><option value="escalated">Escalated cases</option><option value="all">All cases</option>
        </select>
      </label>
      {data.cases.length ? (
        <div className="space-y-4">
          {data.cases.map((item) => {
            const locked = item.status === 'Closed' || (item.status === 'Escalated' && !administrator)
            const canRestrict = item.reportedUserId && !['Administrator', 'Community Moderator'].includes(item.reportedUserRole ?? '')
            return (
              <article key={item.id} className={card}>
                <div className="flex flex-wrap items-center gap-2"><span className="text-xs font-semibold uppercase tracking-wide text-slate-400">Case #{item.id} · Report #{item.reportId}</span><Badge status={item.status} /></div>
                <h3 className="mt-2 font-bold text-slate-900">{item.reason}: {item.target}</h3>
                {item.details && <p className="mt-1 text-sm text-slate-600">{item.details}</p>}
                <p className="mt-2 text-xs text-slate-500">Reported by {item.reporter} · assigned to {item.assignedTo ?? 'nobody'}{item.escalatedTo ? ` · escalated to ${item.escalatedTo} on ${when(item.escalatedAt)}` : ''}</p>
                {item.reportedUser && <p className="mt-1 text-xs text-slate-500">Member: {item.reportedUser} ({item.reportedUserRole}) · <Badge status={item.reportedUserStatus ?? ''} /></p>}
                {item.resolution && <p className="mt-2 text-sm text-slate-700">Resolution: {item.resolution}</p>}
                {item.actions.length > 0 && (
                  <ul className="mt-3 space-y-1 border-t border-stone-100 pt-3 text-sm text-slate-700">
                    {item.actions.map((action, index) => <li key={index}><strong>{action.actionType}</strong> — {action.reason}{action.restrictionEndsAt ? ` (until ${when(action.restrictionEndsAt)})` : ''} <span className="text-xs text-slate-400">by {action.performedBy}, {when(action.createdAt)}</span></li>)}
                  </ul>
                )}
                {!locked && (
                  <div className="mt-4 grid gap-4 border-t border-stone-100 pt-4 lg:grid-cols-2">
                    <form className="space-y-2" onSubmit={(event) => {
                      event.preventDefault()
                      void run(() => moderationApi.updateCase(token, item.id, { findings: text(new FormData(event.currentTarget), 'findings'), assign_to_me: true }), `Findings saved for case #${item.id}.`)
                    }}>
                      <label className="block text-xs font-semibold text-slate-700">Findings<textarea name="findings" defaultValue={item.findings ?? ''} rows={2} maxLength={5000} className={field} /></label>
                      <button disabled={busy} className={smallButton}>Save findings</button>
                    </form>
                    <CaseActionForm canRestrict={Boolean(canRestrict)} hasListing={Boolean(item.itemId)} busy={busy}
                      onSubmit={(body) => void run(() => moderationApi.act(token, item.id, body), `${body.action_type} recorded for case #${item.id}.`)} />
                    {!administrator && item.status !== 'Escalated' && (
                      <form className="space-y-2" onSubmit={(event) => {
                        event.preventDefault()
                        void run(() => moderationApi.escalate(token, item.id, text(new FormData(event.currentTarget), 'reason')), `Case #${item.id} escalated to an administrator.`)
                      }}>
                        <label className="block text-xs font-semibold text-slate-700">Escalate to an administrator — why?<input name="reason" required maxLength={255} className={field} /></label>
                        <button disabled={busy} className={smallButton}>Escalate case</button>
                      </form>
                    )}
                    <form className="space-y-2" onSubmit={(event) => {
                      event.preventDefault()
                      const form = new FormData(event.currentTarget)
                      void run(() => moderationApi.updateCase(token, item.id, { outcome: text(form, 'outcome'), resolution: text(form, 'resolution') }), `Case #${item.id} closed.`)
                    }}>
                      <label className="block text-xs font-semibold text-slate-700">Final resolution<textarea name="resolution" required rows={2} maxLength={5000} className={field} /></label>
                      <div className="flex gap-2"><select name="outcome" aria-label="Outcome" className="rounded-lg border border-stone-300 bg-white px-2 text-sm"><option>Resolved</option><option>Dismissed</option></select><button disabled={busy} className={mainButton}>Close case</button></div>
                    </form>
                  </div>
                )}
                {item.status === 'Escalated' && !administrator && <p className="mt-3 text-xs text-slate-500">An administrator is handling this escalated case.</p>}
              </article>
            )
          })}
        </div>
      ) : <Empty>No moderation cases in this view.</Empty>}
    </>
  )
}

function CaseActionForm({ canRestrict, hasListing, busy, onSubmit }: {
  canRestrict: boolean; hasListing: boolean; busy: boolean; onSubmit: (body: Record<string, string | number>) => void
}) {
  const choices = [...(canRestrict ? ['Warning', ...RESTRICTIONS] : []), ...(hasListing ? ['Listing Removed'] : [])]
  const [actionType, setActionType] = useState(choices[0] ?? '')
  if (!choices.length) return <p className="text-xs text-slate-500">This report does not name a member or listing to act on.</p>
  return (
    <form className="space-y-2" onSubmit={(event) => {
      event.preventDefault()
      const form = new FormData(event.currentTarget)
      const body: Record<string, string | number> = { action_type: actionType, reason: text(form, 'reason') }
      if (RESTRICTIONS.includes(actionType)) body.days = Number(form.get('days'))
      onSubmit(body)
    }}>
      <label className="block text-xs font-semibold text-slate-700">Action
        <select value={actionType} onChange={(event) => setActionType(event.target.value)} className={field}>
          {choices.map((value) => <option key={value}>{value}</option>)}
        </select>
      </label>
      {RESTRICTIONS.includes(actionType) && <label className="block text-xs font-semibold text-slate-700">Days<input name="days" type="number" min={1} max={90} defaultValue={7} required className={field} /></label>}
      <label className="block text-xs font-semibold text-slate-700">Reason<input name="reason" required maxLength={255} className={field} /></label>
      <button disabled={busy} className={smallButton}>Record action</button>
    </form>
  )
}
