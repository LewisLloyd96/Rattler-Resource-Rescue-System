// Building blocks shared by the final-project feature screens.
import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { request } from '../api'

export { request }

export const field = 'mt-1.5 w-full rounded-xl border border-stone-300 bg-white px-3.5 py-2.5 text-sm'
export const smallButton = 'rounded-lg border border-stone-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-stone-50 disabled:opacity-50'
export const dangerButton = 'rounded-lg border border-red-200 bg-white px-3 py-2 text-xs font-semibold text-red-700 hover:bg-red-50 disabled:opacity-50'
export const mainButton = 'rounded-xl bg-emerald-900 px-5 py-3 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-60'
export const panel = 'mb-6 space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm'
export const card = 'rounded-2xl border border-stone-200 bg-white p-5 shadow-sm'

export type FeatureProps = { token: string }

export function text(form: FormData, name: string) {
  return String(form.get(name) ?? '').trim()
}

export function when(value: string | null | undefined) {
  return value ? new Date(value).toLocaleString() : '—'
}

/** Load data for a screen and reload it after a change. */
export function useData<T>(loader: (signal: AbortSignal) => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  const [version, setVersion] = useState(0)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const load = useCallback(loader, deps)
  useEffect(() => {
    const controller = new AbortController()
    setError('')
    load(controller.signal)
      .then((result) => { if (!controller.signal.aborted) setData(result) })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : 'Could not load data.')
      })
    return () => controller.abort()
  }, [load, version])
  return { data, error, reload: () => setVersion((value) => value + 1) }
}

type FeedbackState = { kind: 'success' | 'error'; message: string } | null

/** Run a create/update call, show the result, and report whether it worked. */
export function useAction(onDone?: () => void) {
  const [feedback, setFeedback] = useState<FeedbackState>(null)
  const [busy, setBusy] = useState(false)
  async function run(action: () => Promise<unknown>, success: string) {
    setBusy(true)
    setFeedback(null)
    try {
      await action()
      setFeedback({ kind: 'success', message: success })
      onDone?.()
      return true
    } catch (reason) {
      setFeedback({ kind: 'error', message: reason instanceof Error ? reason.message : 'The action failed.' })
      return false
    } finally {
      setBusy(false)
    }
  }
  return { feedback, busy, run, setFeedback }
}

export function Feedback({ value }: { value: FeedbackState }) {
  if (!value) return null
  return (
    <div role={value.kind === 'error' ? 'alert' : 'status'} className={`mb-5 rounded-xl border px-4 py-3 text-sm ${value.kind === 'error' ? 'border-red-200 bg-red-50 text-red-800' : 'border-emerald-200 bg-emerald-50 text-emerald-900'}`}>
      {value.message}
    </div>
  )
}

export function Heading({ eyebrow, title, description }: { eyebrow: string; title: string; description: string }) {
  return (
    <div className="mb-6">
      <p className="text-xs font-bold uppercase tracking-[0.16em] text-rattler-orange-dark">{eyebrow}</p>
      <h2 className="mt-2 text-2xl font-bold tracking-tight text-slate-950">{title}</h2>
      <p className="mt-1 text-sm text-slate-500">{description}</p>
    </div>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="rounded-xl border border-dashed border-stone-300 bg-stone-50 px-5 py-8 text-center text-sm text-slate-500">{children}</div>
}

export function Badge({ status }: { status: string }) {
  const tone = ['Active', 'Available', 'Completed', 'Resolved', 'Accepted', 'Distributed', 'Approved', 'Closed'].includes(status)
    ? 'bg-emerald-50 text-emerald-700 ring-emerald-600/15'
    : ['Pending', 'Pending Review', 'Under Review', 'Reserved', 'Planned', 'Scheduled', 'Open', 'In Progress'].includes(status)
      ? 'bg-amber-50 text-amber-800 ring-amber-600/15'
      : ['Escalated', 'Disputed', 'Suspended', 'Rejected', 'Failed'].includes(status)
        ? 'bg-red-50 text-red-700 ring-red-600/15'
        : 'bg-stone-100 text-stone-600 ring-stone-500/15'
  return <span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ring-inset ${tone}`}>{status}</span>
}

export function Stat({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className={card}>
      <p className="text-sm font-medium text-slate-500">{label}</p>
      <p className="mt-2 text-2xl font-bold tracking-tight text-slate-950">{value}</p>
    </div>
  )
}

export function Table({ head, children }: { head: string[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto rounded-2xl border border-stone-200 bg-white shadow-sm">
      <table className="w-full min-w-[640px] text-left text-sm">
        <thead className="bg-stone-50 text-xs font-semibold uppercase tracking-wide text-slate-500"><tr>{head.map((label) => <th key={label} className="px-4 py-3">{label}</th>)}</tr></thead>
        <tbody className="divide-y divide-stone-100">{children}</tbody>
      </table>
    </div>
  )
}

export const cell = 'px-4 py-3 align-top text-slate-600'

export function Loading({ error }: { error: string }) {
  return error
    ? <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div>
    : <div role="status" className="rounded-xl border border-emerald-100 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">Loading live data from the database…</div>
}
