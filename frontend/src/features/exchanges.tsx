// Exchanges, collection drives, problem reports, reuse history and receiving items for an organization.
import { useState, type FormEvent } from 'react'
import { MapPin, Search } from 'lucide-react'
import {
  Badge, Empty, Feedback, Heading, Loading, Stat, Table, card, cell, dangerButton, field, mainButton, panel, request,
  smallButton, text, useAction, useData, when, type FeatureProps,
} from './shared'

type Exchange = {
  reservationId: number; reservationStatus: string; reservedAt: string; note: string | null
  itemId: number; itemTitle: string; itemLocation: string; giver: string; receiver: string; isGiver: boolean
  exchangeId: number | null; pickupTime: string | null; pickupLocation: string | null; exchangeStatus: string | null
  giverConfirmedAt: string | null; receiverConfirmedAt: string | null; completedAt: string | null
}
type DriveEvent = {
  id: number; title: string; type: string; status: string; location: string; description: string | null
  instructions: string | null; startAt: string; endAt: string; organization: string; acceptedCategories: string | null
}
type HistoryRow = { reservationId: number; item: string; category: string; estimatedValue: number | null; completedAt: string; giver: string; receiver: string }
type History = {
  scope: string; received: HistoryRow[]; given: HistoryRow[]
  donations: { id: number; item: string; event: string; organization: string; status: string }[]
  totals: { itemsReceived: number; itemsGiven: number; driveDonations: number; estimatedValue: number }
}
type MyReport = { id: number; reason: string; details: string; status: string; createdAt: string; target: string; resolution: string | null }
type AvailableItem = { id: number; title: string; description: string; category: string; condition: string; quantity: number; location: string; owner: string; ownerType: string; mainPhoto: string | null }
type CategoryOption = { id: number; name: string; isActive: boolean }
type ReportTarget = { id: number; title: string }

export const exchangeApi = {
  exchanges: (token: string, signal?: AbortSignal) => request<{ exchanges: Exchange[] }>('/exchanges/', { token, signal }),
  schedule: (token: string, body: { reservation_id: number; pickup_time: string; pickup_location: string }) =>
    request<{ id: number }>('/exchanges/', { token, method: 'POST', body }),
  confirm: (token: string, exchangeId: number) =>
    request<{ status: string }>(`/exchanges/${exchangeId}/confirm/`, { token, method: 'POST', body: {} }),
  cancelExchange: (token: string, exchangeId: number) =>
    request<{ status: string }>(`/exchanges/${exchangeId}/cancel/`, { token, method: 'POST', body: {} }),
  reports: (token: string, signal?: AbortSignal) => request<{ reports: MyReport[]; reasons: string[] }>('/reports/submit/', { token, signal }),
  reportContext: (token: string, signal?: AbortSignal) =>
    request<{ items: ReportTarget[]; exchanges: ReportTarget[]; events: ReportTarget[]; reasons: string[] }>('/reports/context/', { token, signal }),
  report: (token: string, body: Record<string, string | number>) => request<{ id: number }>('/reports/submit/', { token, method: 'POST', body }),
  history: (token: string, signal?: AbortSignal) => request<History>('/history/', { token, signal }),
  available: (token: string, q: string, signal?: AbortSignal) =>
    request<{ organization: { name: string }; items: AvailableItem[]; categories: string[] }>(`/receive-items/?q=${encodeURIComponent(q)}`, { token, signal }),
  receive: (token: string, itemId: number, note: string) =>
    request<{ id: number; receivedFor: string }>(`/receive-items/${itemId}/reserve/`, { token, method: 'POST', body: { note } }),
  drives: (token: string, signal?: AbortSignal) =>
    request<{ events: DriveEvent[]; contributions: { id: number; eventId: number; item: string; event: string; status: string }[] }>('/events/', { token, signal }),
  contribute: (token: string, eventId: number, body: Record<string, string | number>) =>
    request<{ id: number }>(`/events/${eventId}/contribute/`, { token, method: 'POST', body }),
  categories: (token: string, signal?: AbortSignal) => request<{ categories: CategoryOption[] }>('/categories/', { token, signal }),
}

/** Arrange and Complete Exchange / Arrange Department Exchange / Manage Organization Exchanges. */
export function ExchangesPanel({ token, title = 'Exchanges' }: FeatureProps & { title?: string }) {
  const { data, error, reload } = useData((signal) => exchangeApi.exchanges(token, signal), [token])
  const { feedback, busy, run } = useAction(reload)
  const [scheduling, setScheduling] = useState<number | null>(null)
  if (!data) return <Loading error={error} />
  const open = data.exchanges.filter((row) => row.reservationStatus !== 'Completed')
  const done = data.exchanges.filter((row) => row.reservationStatus === 'Completed')

  function schedule(event: FormEvent<HTMLFormElement>, reservationId: number) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    void run(() => exchangeApi.schedule(token, {
      reservation_id: reservationId, pickup_time: text(form, 'pickup_time'), pickup_location: text(form, 'pickup_location'),
    }), 'Pickup scheduled. The other side was notified.').then((ok) => { if (ok) setScheduling(null) })
  }

  return (
    <>
      <Heading eyebrow="Pickups and handovers" title={title} description="Agree on a pickup time and place, then both sides confirm the handover to complete the exchange." />
      <Feedback value={feedback} />
      <h3 className="mb-3 text-lg font-bold text-slate-900">Open exchanges</h3>
      {open.length ? (
        <div className="mb-8 grid gap-4 lg:grid-cols-2">
          {open.map((row) => {
            const myConfirmation = row.isGiver ? row.giverConfirmedAt : row.receiverConfirmedAt
            const theirConfirmation = row.isGiver ? row.receiverConfirmedAt : row.giverConfirmedAt
            return (
              <article key={row.reservationId} className={card}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-semibold uppercase tracking-wide text-slate-400">Reservation #{row.reservationId} · {row.isGiver ? 'You are giving' : 'You are receiving'}</span>
                  <Badge status={row.exchangeStatus ?? 'Not scheduled'} />
                </div>
                <h4 className="mt-2 font-bold text-slate-900">{row.itemTitle}</h4>
                <p className="mt-1 text-sm text-slate-600">From {row.giver} to {row.receiver}</p>
                {row.note && <p className="mt-1 text-xs text-slate-500">Note: {row.note}</p>}
                {row.exchangeId ? (
                  <div className="mt-3 rounded-xl bg-stone-50 p-3 text-sm text-slate-700">
                    <p className="flex items-center gap-1.5"><MapPin size={14} aria-hidden />{row.pickupLocation} · {when(row.pickupTime)}</p>
                    <p className="mt-1 text-xs text-slate-500">Your confirmation: {myConfirmation ? when(myConfirmation) : 'not yet'} · Other side: {theirConfirmation ? when(theirConfirmation) : 'not yet'}</p>
                  </div>
                ) : <p className="mt-3 text-sm text-slate-500">No pickup scheduled yet. Suggested location: {row.itemLocation}</p>}
                <div className="mt-3 flex flex-wrap gap-2">
                  {row.exchangeStatus === 'Scheduled' && !myConfirmation && (
                    <button type="button" disabled={busy} className={smallButton} onClick={() => void run(() => exchangeApi.confirm(token, row.exchangeId!), row.isGiver ? 'Handover confirmed.' : 'Pickup confirmed.')}>{row.isGiver ? 'Confirm handover' : 'Confirm pickup'}</button>
                  )}
                  {(!row.exchangeStatus || row.exchangeStatus === 'Scheduled') && (
                    <button type="button" className={smallButton} onClick={() => setScheduling(scheduling === row.reservationId ? null : row.reservationId)}>
                      {row.exchangeId ? 'Reschedule' : 'Schedule pickup'}
                    </button>
                  )}
                  {row.exchangeId && row.exchangeStatus === 'Scheduled' && (
                    <button type="button" disabled={busy} className={dangerButton} onClick={() => void run(() => exchangeApi.cancelExchange(token, row.exchangeId!), 'Exchange cancelled and the reservation released.')}>Cancel exchange</button>
                  )}
                </div>
                {scheduling === row.reservationId && (
                  <form className="mt-3 grid gap-3 sm:grid-cols-2" onSubmit={(event) => schedule(event, row.reservationId)}>
                    <label className="block text-xs">Pickup time<input name="pickup_time" type="datetime-local" required className={field} /></label>
                    <label className="block text-xs">Pickup location<input name="pickup_location" required maxLength={200} defaultValue={row.pickupLocation ?? row.itemLocation} className={field} /></label>
                    <div><button disabled={busy} className={smallButton}>Save pickup</button></div>
                  </form>
                )}
              </article>
            )
          })}
        </div>
      ) : <div className="mb-8"><Empty>No open reservations need an exchange right now.</Empty></div>}
      <h3 className="mb-3 text-lg font-bold text-slate-900">Completed exchanges</h3>
      {done.length ? (
        <Table head={['Item', 'Giver', 'Receiver', 'Completed']}>
          {done.map((row) => <tr key={row.reservationId}><td className={`${cell} font-medium text-slate-900`}>{row.itemTitle}</td><td className={cell}>{row.giver}</td><td className={cell}>{row.receiver}</td><td className={cell}>{when(row.completedAt ?? row.reservedAt)}</td></tr>)}
        </Table>
      ) : <Empty>No completed exchanges yet.</Empty>}
    </>
  )
}

/** Participate in Collection Drives. */
export function CollectionDrivesPanel({ token }: FeatureProps) {
  const { data, error, reload } = useData(async (signal) => {
    const [drives, categories] = await Promise.all([exchangeApi.drives(token, signal), exchangeApi.categories(token, signal)])
    return { ...drives, categories: categories.categories.filter((category) => category.isActive) }
  }, [token])
  const { feedback, busy, run } = useAction(reload)
  const [contributing, setContributing] = useState<number | null>(null)
  if (!data) return <Loading error={error} />

  function contribute(event: FormEvent<HTMLFormElement>, eventId: number) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const body: Record<string, string | number> = {
      title: text(form, 'title'), description: text(form, 'description'), category_id: Number(form.get('category_id')),
      item_condition: text(form, 'item_condition'), quantity: Number(form.get('quantity')), pickup_location: text(form, 'pickup_location'),
    }
    const imageUrl = text(form, 'image_url')
    if (imageUrl) body.image_url = imageUrl
    void run(() => exchangeApi.contribute(token, eventId, body), 'Thank you! The organization will review your donation.').then((ok) => { if (ok) setContributing(null) })
  }

  return (
    <>
      <Heading eyebrow="Give together" title="Collection drives & giveaways" description="Donate items to a student organization's collection drive, or find a giveaway near you." />
      <Feedback value={feedback} />
      {data.events.length ? (
        <div className="mb-8 grid gap-4 lg:grid-cols-2">
          {data.events.map((event) => (
            <article key={event.id} className={card}>
              <div className="flex items-center justify-between gap-2"><span className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-800">{event.type}</span><Badge status={event.status} /></div>
              <h3 className="mt-3 font-bold text-slate-900">{event.title}</h3>
              <p className="text-sm text-slate-500">Hosted by {event.organization}</p>
              {event.description && <p className="mt-2 text-sm text-slate-600">{event.description}</p>}
              {event.instructions && <p className="mt-1 text-sm text-slate-600">{event.instructions}</p>}
              <p className="mt-2 text-xs text-slate-500">{when(event.startAt)} – {when(event.endAt)} · {event.location}</p>
              {event.acceptedCategories && <p className="mt-1 text-xs text-slate-500">Accepts: {event.acceptedCategories}</p>}
              {event.type === 'Collection Drive' && (
                <button type="button" className={`mt-3 ${smallButton}`} onClick={() => setContributing(contributing === event.id ? null : event.id)}>Donate an item</button>
              )}
              {contributing === event.id && (
                <form className="mt-3 space-y-3" onSubmit={(formEvent) => contribute(formEvent, event.id)}>
                  <label className="block text-xs">Item name<input name="title" required maxLength={150} className={field} /></label>
                  <label className="block text-xs">Description<textarea name="description" required rows={2} className={field} /></label>
                  <div className="grid gap-3 sm:grid-cols-3">
                    <label className="block text-xs">Category<select name="category_id" required className={field}>{data.categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}</select></label>
                    <label className="block text-xs">Condition<select name="item_condition" className={field}>{['New', 'Like New', 'Good', 'Fair', 'Poor'].map((value) => <option key={value}>{value}</option>)}</select></label>
                    <label className="block text-xs">Quantity<input name="quantity" type="number" min={1} defaultValue={1} required className={field} /></label>
                  </div>
                  <label className="block text-xs">Drop-off location<input name="pickup_location" required maxLength={200} defaultValue={event.location} className={field} /></label>
                  <label className="block text-xs">Photo URL <span className="text-slate-400">(optional)</span><input name="image_url" type="url" maxLength={500} placeholder="https://..." className={field} /></label>
                  <button disabled={busy} className={mainButton}>Submit donation</button>
                </form>
              )}
            </article>
          ))}
        </div>
      ) : <div className="mb-8"><Empty>No drives or giveaways are planned right now.</Empty></div>}
      <h3 className="mb-3 text-lg font-bold text-slate-900">My donations</h3>
      {data.contributions.length ? (
        <Table head={['Item', 'Drive', 'Status']}>
          {data.contributions.map((row) => <tr key={row.id}><td className={`${cell} font-medium text-slate-900`}>{row.item}</td><td className={cell}>{row.event}</td><td className={cell}><Badge status={row.status} /></td></tr>)}
        </Table>
      ) : <Empty>You have not donated to a drive yet.</Empty>}
    </>
  )
}

/** Report Item or Exchange Problem / Report Problem. */
export function ReportProblemPanel({ token }: FeatureProps) {
  const { data, error, reload } = useData(async (signal) => {
    const [mine, context] = await Promise.all([exchangeApi.reports(token, signal), exchangeApi.reportContext(token, signal)])
    return { ...mine, ...context }
  }, [token])
  const { feedback, busy, run } = useAction(reload)
  const [targetType, setTargetType] = useState('item')
  if (!data) return <Loading error={error} />

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const formElement = event.currentTarget
    const form = new FormData(formElement)
    const body: Record<string, string | number> = { target_type: targetType, reason: text(form, 'reason'), details: text(form, 'details') }
    if (targetType === 'user') body.email = text(form, 'email')
    else body.target_id = Number(form.get('target_id'))
    void run(() => exchangeApi.report(token, body), 'Report sent to the community moderators.').then((ok) => { if (ok) formElement.reset() })
  }

  const targets: Record<string, ReportTarget[]> = { item: data.items, exchange: data.exchanges, event: data.events }
  return (
    <>
      <Heading eyebrow="Keep exchanges safe" title="Report a problem" description="Tell the moderators about an inaccurate listing, a problem with an exchange, a collection event, or another member." />
      <Feedback value={feedback} />
      <form onSubmit={submit} className={`${panel} max-w-2xl`}>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block text-sm">What are you reporting?
            <select value={targetType} onChange={(event) => setTargetType(event.target.value)} className={field}>
              <option value="item">A listing</option><option value="exchange">An exchange</option><option value="event">A collection drive or giveaway</option><option value="user">A member</option>
            </select>
          </label>
          {targetType === 'user'
            ? <label className="block text-sm">Member's FAMU email<input name="email" type="email" required className={field} /></label>
            : <label className="block text-sm">Select {targetType === 'item' ? 'listing' : targetType === 'exchange' ? 'exchange' : 'event'}
                <select name="target_id" required defaultValue="" className={field}>
                  <option value="" disabled>Choose an option</option>
                  {targets[targetType].map((target) => <option key={target.id} value={target.id}>{target.title} (#{target.id})</option>)}
                </select>
              </label>}
        </div>
        <label className="block text-sm">Reason<select name="reason" className={field}>{data.reasons.map((reason) => <option key={reason}>{reason}</option>)}</select></label>
        <label className="block text-sm">What happened?<textarea name="details" required maxLength={5000} rows={3} className={field} /></label>
        <button disabled={busy} className={mainButton}>Submit report</button>
      </form>
      <h3 className="mb-3 text-lg font-bold text-slate-900">My reports</h3>
      {data.reports.length ? (
        <Table head={['Report', 'About', 'Reason', 'Status', 'Outcome']}>
          {data.reports.map((row) => <tr key={row.id}><td className={cell}>#{row.id}<span className="block text-xs">{when(row.createdAt)}</span></td><td className={`${cell} font-medium text-slate-900`}>{row.target}</td><td className={cell}>{row.reason}</td><td className={cell}><Badge status={row.status} /></td><td className={cell}>{row.resolution ?? '—'}</td></tr>)}
        </Table>
      ) : <Empty>You have not submitted any reports.</Empty>}
    </>
  )
}

/** View Personal / Department / Organization Reuse History. */
export function ReuseHistoryPanel({ token }: FeatureProps) {
  const { data, error } = useData((signal) => exchangeApi.history(token, signal), [token])
  if (!data) return <Loading error={error} />
  const rows = (list: HistoryRow[], other: 'giver' | 'receiver') => list.map((row) => (
    <tr key={row.reservationId}><td className={`${cell} font-medium text-slate-900`}>{row.item}</td><td className={cell}>{row.category}</td><td className={cell}>{row[other]}</td><td className={cell}>{row.estimatedValue ? `$${row.estimatedValue.toFixed(2)}` : '—'}</td><td className={cell}>{when(row.completedAt)}</td></tr>
  ))
  return (
    <>
      <Heading eyebrow="Your impact" title="Reuse history" description={`Completed exchanges for ${data.scope === 'Personal' ? 'your account' : data.scope}.`} />
      <div className="mb-7 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="Items received" value={data.totals.itemsReceived} />
        <Stat label="Items given" value={data.totals.itemsGiven} />
        <Stat label="Drive donations" value={data.totals.driveDonations} />
        <Stat label="Estimated value reused" value={`$${data.totals.estimatedValue.toFixed(2)}`} />
      </div>
      <h3 className="mb-3 text-lg font-bold text-slate-900">Received</h3>
      {data.received.length ? <Table head={['Item', 'Category', 'From', 'Value', 'Completed']}>{rows(data.received, 'giver')}</Table> : <Empty>No completed items received yet.</Empty>}
      <h3 className="mb-3 mt-8 text-lg font-bold text-slate-900">Given</h3>
      {data.given.length ? <Table head={['Item', 'Category', 'To', 'Value', 'Completed']}>{rows(data.given, 'receiver')}</Table> : <Empty>No completed items given yet.</Empty>}
      {data.donations.length > 0 && (<>
        <h3 className="mb-3 mt-8 text-lg font-bold text-slate-900">Drive donations</h3>
        <Table head={['Item', 'Drive', 'Organization', 'Status']}>{data.donations.map((row) => <tr key={row.id}><td className={`${cell} font-medium text-slate-900`}>{row.item}</td><td className={cell}>{row.event}</td><td className={cell}>{row.organization}</td><td className={cell}><Badge status={row.status} /></td></tr>)}</Table>
      </>)}
    </>
  )
}

/** Search and Receive Items for Department / Reserve or Receive Items for Organization. */
export function ReceiveItemsPanel({ token }: FeatureProps) {
  const [query, setQuery] = useState('')
  const { data, error, reload } = useData((signal) => exchangeApi.available(token, query, signal), [token, query])
  const { feedback, busy, run } = useAction(reload)
  if (!data) return <Loading error={error} />
  return (
    <>
      <Heading eyebrow="Receive for your group" title="Find items to receive" description={`Search free items on campus and reserve them for ${data.organization.name}.`} />
      <Feedback value={feedback} />
      <label className="mb-5 flex items-center gap-2 rounded-xl border border-stone-200 bg-white px-3.5 py-2.5 text-slate-400 shadow-sm">
        <Search size={17} aria-hidden />
        <input aria-label="Search items to receive" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search by item, category or owner" className="w-full bg-transparent text-sm text-slate-800 outline-none" />
      </label>
      {data.items.length ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {data.items.map((item) => (
            <article key={item.id} className={card}>
              {item.mainPhoto && <img src={item.mainPhoto} alt={item.title} className="mb-3 h-40 w-full rounded-xl object-cover" />}
              <span className="rounded-full bg-stone-100 px-2.5 py-1 text-xs font-medium text-slate-600">{item.category}</span>
              <h3 className="mt-3 font-semibold text-slate-900">{item.title}</h3>
              <p className="mt-1 line-clamp-2 text-sm text-slate-500">{item.description}</p>
              <p className="mt-2 text-xs text-slate-500">{item.condition} · quantity {item.quantity} · {item.location}</p>
              <p className="text-xs text-slate-400">Shared by {item.owner}</p>
              <form className="mt-3 flex gap-2" onSubmit={(event) => {
                event.preventDefault()
                const note = text(new FormData(event.currentTarget), 'note')
                void run(() => exchangeApi.receive(token, item.id, note), `Reserved “${item.title}” for ${data.organization.name}.`)
              }}>
                <input name="note" aria-label={`Pickup note for ${item.title}`} placeholder="Pickup note (optional)" maxLength={1000} className={`${field} mt-0`} />
                <button disabled={busy} className={smallButton}>Reserve</button>
              </form>
            </article>
          ))}
        </div>
      ) : <Empty>No available items match your search.</Empty>}
    </>
  )
}
