// Student organization use cases: organization listings, drive donations and giveaway distribution.
import { useState, type FormEvent } from 'react'
import type { CollectionEvent, EventItem, OrganizationWorkspace } from '../data'
import {
  Badge, Empty, card, field, mainButton, panel, request, smallButton, dangerButton, text, useData,
  type FeatureProps,
} from './shared'

// These forms live on App screens that reload after a change, so App runs the action and shows the result.
type AppAction = { run: (action: () => Promise<unknown>, success: string) => Promise<boolean>; busy: boolean }

export const organizationApi = {
  categories: (token: string, signal?: AbortSignal) =>
    request<{ categories: { id: number; name: string; isActive: boolean }[] }>('/categories/', { token, signal }),
  createListing: (token: string, body: Record<string, string | number>) =>
    request<{ id: number; status: string }>('/organization/listings/', { token, method: 'POST', body }),
  eventItem: (token: string, eventItemId: number, action: 'accept' | 'reject' | 'make_available' | 'distribute') =>
    request<{ status: string }>(`/organization/event-items/${eventItemId}/`, { token, method: 'PATCH', body: { action } }),
  addGiveawayItem: (token: string, eventId: number, itemId: number) =>
    request<{ id: number }>(`/organization/events/${eventId}/items/`, { token, method: 'POST', body: { item_id: itemId } }),
  eventStatus: (token: string, eventId: number, status: string) =>
    request<{ status: string }>(`/organization/events/${eventId}/`, { token, method: 'PATCH', body: { status } }),
}

/** List Organization Items. */
export function OrganizationListingForm({ token, run, busy }: FeatureProps & AppAction) {
  const { data } = useData((signal) => organizationApi.categories(token, signal), [token])
  const [open, setOpen] = useState(false)

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const formElement = event.currentTarget
    const form = new FormData(formElement)
    void run(() => organizationApi.createListing(token, {
      title: text(form, 'title'), description: text(form, 'description'), category_id: Number(form.get('category_id')),
      item_condition: text(form, 'item_condition'), quantity: Number(form.get('quantity')), pickup_location: text(form, 'pickup_location'),
    }), 'Organization listing created.').then((ok) => { if (ok) formElement.reset() })
  }

  return (
    <div className="mb-8">
      {!open ? <button type="button" className={mainButton} onClick={() => setOpen(true)}>List an organization item</button> : (
        <form onSubmit={submit} className={`${panel} max-w-2xl`}>
          <h3 className="font-bold text-slate-900">List an organization item</h3>
          <label className="block text-sm">Item name<input name="title" required maxLength={150} className={field} /></label>
          <label className="block text-sm">Description<textarea name="description" required rows={3} className={field} /></label>
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="block text-sm">Category<select name="category_id" required className={field}>{data?.categories.filter((category) => category.isActive).map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}</select></label>
            <label className="block text-sm">Condition<select name="item_condition" className={field}>{['New', 'Like New', 'Good', 'Fair', 'Poor'].map((value) => <option key={value}>{value}</option>)}</select></label>
            <label className="block text-sm">Quantity<input name="quantity" type="number" min={1} defaultValue={1} required className={field} /></label>
          </div>
          <label className="block text-sm">Pickup location<input name="pickup_location" required maxLength={200} className={field} /></label>
          <div className="flex gap-2"><button disabled={busy} className={mainButton}>Create listing</button><button type="button" className={smallButton} onClick={() => setOpen(false)}>Close</button></div>
        </form>
      )}
    </div>
  )
}

const donationActions: Record<string, { action: 'accept' | 'reject' | 'make_available' | 'distribute'; label: string; danger?: boolean }[]> = {
  Pending: [{ action: 'accept', label: 'Accept donation' }, { action: 'reject', label: 'Decline', danger: true }],
  Accepted: [{ action: 'make_available', label: 'Offer to campus' }, { action: 'distribute', label: 'Mark distributed' }],
  Available: [{ action: 'distribute', label: 'Mark distributed' }],
}

/** Manage Drive Donations and Manage Giveaway Distribution. */
export function EventManager({ token, workspace, run, busy }: FeatureProps & AppAction & { workspace: OrganizationWorkspace }) {
  const usedItems = new Set(workspace.eventItems.map((eventItem) => eventItem.itemId))
  const giveawayChoices = workspace.listings.filter((item) => ['Available', 'Pending Review'].includes(item.status) && !usedItems.has(item.id))

  if (!workspace.events.length) return <Empty>Your organization has no drives or giveaways in the database.</Empty>
  return (
    <>
      <div className="grid gap-4 lg:grid-cols-2">
        {workspace.events.map((event: CollectionEvent) => {
          const items = workspace.eventItems.filter((eventItem: EventItem) => eventItem.eventId === event.id)
          const open = ['Planned', 'Active'].includes(event.status)
          return (
            <article key={event.id} className={card}>
              <div className="flex items-center justify-between gap-3"><span className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-800">{event.type}</span><Badge status={event.status} /></div>
              <h4 className="mt-3 font-bold text-slate-900">{event.title}</h4>
              {event.description && <p className="mt-1 text-sm leading-6 text-slate-500">{event.description}</p>}
              {event.instructions && <p className="mt-1 text-sm text-slate-600">{event.instructions}</p>}
              <p className="mt-3 text-xs text-slate-500">{event.date} · {event.location}</p>
              {open && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {event.status === 'Planned' && <button type="button" disabled={busy} className={smallButton} onClick={() => void run(() => organizationApi.eventStatus(token, event.id, 'Active'), `${event.title} started.`)}>Start event</button>}
                  <button type="button" disabled={busy} className={smallButton} onClick={() => void run(() => organizationApi.eventStatus(token, event.id, 'Completed'), `${event.title} completed.`)}>Mark completed</button>
                  <button type="button" disabled={busy} className={dangerButton} onClick={() => void run(() => organizationApi.eventStatus(token, event.id, 'Cancelled'), `${event.title} cancelled.`)}>Cancel event</button>
                </div>
              )}
              <h5 className="mt-4 border-t border-stone-100 pt-3 text-xs font-bold uppercase tracking-wide text-slate-500">{event.type === 'Giveaway' ? 'Items to give away' : 'Donations'}</h5>
              {items.length ? (
                <ul className="mt-2 space-y-3">
                  {items.map((eventItem) => (
                    <li key={eventItem.itemId} className="text-sm">
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate text-slate-700">{eventItem.title}<span className="block text-xs text-slate-400">from {eventItem.contributor}</span></span>
                        <Badge status={eventItem.status} />
                      </div>
                      {eventItem.id !== undefined && donationActions[eventItem.status] && (
                        <div className="mt-1.5 flex flex-wrap gap-2">
                          {donationActions[eventItem.status].map(({ action, label, danger }) => (
                            <button key={action} type="button" disabled={busy} className={danger ? dangerButton : smallButton}
                              onClick={() => void run(() => organizationApi.eventItem(token, eventItem.id!, action), `${eventItem.title}: ${label.toLowerCase()} saved.`)}>
                              {label}
                            </button>
                          ))}
                        </div>
                      )}
                    </li>
                  ))}
                </ul>
              ) : <p className="mt-2 text-sm text-slate-500">No items yet.</p>}
              {event.type === 'Giveaway' && open && (
                giveawayChoices.length ? (
                  <form className="mt-3 flex gap-2" onSubmit={(formEvent) => {
                    formEvent.preventDefault()
                    const itemId = Number(new FormData(formEvent.currentTarget).get('item_id'))
                    void run(() => organizationApi.addGiveawayItem(token, event.id, itemId), 'Item added to the giveaway.')
                  }}>
                    <select name="item_id" aria-label={`Organization item to add to ${event.title}`} className={`${field} mt-0`}>
                      {giveawayChoices.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}
                    </select>
                    <button disabled={busy} className={smallButton}>Add item</button>
                  </form>
                ) : <p className="mt-3 text-xs text-slate-500">List an organization item to add it to this giveaway.</p>
              )}
            </article>
          )
        })}
      </div>
    </>
  )
}
