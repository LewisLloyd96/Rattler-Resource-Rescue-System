"""Part 3 - Student Organization Representative: List Organization Items, Reserve or
Receive Items for Organization, Manage Drive Donations, Manage Giveaway Distribution,
Manage Organization Exchanges, View Organization Activity History, Generate
Organization Activity Report (plus the existing profile and event use cases)."""
from datetime import datetime, timedelta

from final_common import RUN, call, check, login, sql

TITLE = 'Part 3: student organizations'


def run():
    org, campus, dept = login('org'), login('campus'), login('dept')
    category = sql("SELECT category_id FROM category WHERE name = 'Dorm Essentials'")[0]['category_id']
    listing = {'title': f'Club tote bags {RUN}', 'description': 'Reusable canvas totes.', 'category_id': category,
               'item_condition': 'New', 'quantity': 20, 'pickup_location': 'Student Union, Room 214'}
    status, item = call('organization/listings/', 'POST', listing, org)
    row = sql('SELECT owner_organization_id FROM item WHERE item_id = %s', [item.get('id', 0)])
    check('UC List Organization Items: listing owned by the organization in MySQL', status == 201 and row and row[0]['owner_organization_id'] == 4, status)
    status, _ = call('organization/listings/', 'POST', {**listing, 'quantity': 0}, org)
    check('  quantity 0 is rejected', status == 400, status)
    status, _ = call('organization/listings/', 'POST', listing, dept)
    check('  a department representative cannot post as a student organization', status == 403, status)
    status, _ = call(f"organization/listings/{item['id']}/", 'PATCH', {'quantity': 15}, org)
    check('  the organization can edit its listing', status == 200 and sql('SELECT quantity FROM item WHERE item_id = %s', [item['id']])[0]['quantity'] == 15)

    status, body = call('receive-items/', token=org)
    target = next((row for row in body.get('items', []) if row['ownerType'] != 'Student Organization'), None)
    status, reserved = call(f"receive-items/{target['id']}/reserve/", 'POST', {'note': 'For our drive'}, org)
    row = sql('SELECT receiver_organization_id FROM reservation WHERE reservation_id = %s', [reserved.get('id', 0)])
    check('UC Reserve or Receive Items for Organization: reserved for the club', status == 201 and row and row[0]['receiver_organization_id'] == 4, status)
    status, body = call('exchanges/', token=org)
    check('UC Manage Organization Exchanges: the club sees its exchanges',
          status == 200 and any(row['reservationId'] == reserved.get('id') for row in body['exchanges']))
    pickup = (datetime.now() + timedelta(days=2)).strftime('%Y-%m-%dT%H:%M')
    status, _ = call('exchanges/', 'POST', {'reservation_id': reserved['id'], 'pickup_time': pickup, 'pickup_location': 'Student Union'}, org)
    check('  the club schedules the pickup', status == 201, status)

    pending = sql("SELECT ei.event_item_id FROM event_item ei JOIN collection_event e USING (event_id) "
                  "WHERE e.organization_id = 4 AND ei.distribution_status = 'Pending' ORDER BY ei.event_item_id DESC LIMIT 1")
    if not pending:  # Part 2 normally leaves one; otherwise donate one now.
        drive = sql("SELECT event_id FROM collection_event WHERE organization_id = 4 AND event_type = 'Collection Drive' LIMIT 1")[0]['event_id']
        call(f'events/{drive}/contribute/', 'POST', {**listing, 'title': f'Donated mug {RUN}', 'quantity': 1}, campus)
        pending = sql("SELECT ei.event_item_id FROM event_item ei JOIN collection_event e USING (event_id) "
                      "WHERE e.organization_id = 4 AND ei.distribution_status = 'Pending' ORDER BY ei.event_item_id DESC LIMIT 1")
    donation = pending[0]['event_item_id']
    status, _ = call(f'organization/event-items/{donation}/', 'PATCH', {'action': 'distribute'}, org)
    check('UC Manage Drive Donations: a pending donation cannot be distributed before it is accepted', status == 400, status)
    status, _ = call(f'organization/event-items/{donation}/', 'PATCH', {'action': 'accept'}, org)
    row = sql('SELECT ei.distribution_status, ei.received_at, i.owner_organization_id FROM event_item ei JOIN item i USING (item_id) WHERE event_item_id = %s', [donation])[0]
    check('  accepting records receipt and transfers the item to the club',
          status == 200 and row['distribution_status'] == 'Accepted' and row['received_at'] and row['owner_organization_id'] == 4, row['distribution_status'])
    status, _ = call(f'organization/event-items/{donation}/', 'PATCH', {'action': 'accept'}, dept)
    check('  other roles cannot manage donations', status == 403, status)

    giveaway = sql("SELECT event_id FROM collection_event WHERE organization_id = 4 AND event_type = 'Giveaway' AND status IN ('Planned', 'Active') LIMIT 1")
    if not giveaway:
        start = datetime.now() + timedelta(days=3)
        call('organization/events/', 'POST', {'event_type': 'Giveaway', 'title': f'Tote giveaway {RUN}', 'location': 'Set Plaza',
             'start_at': start.strftime('%Y-%m-%dT%H:%M'), 'end_at': (start + timedelta(hours=3)).strftime('%Y-%m-%dT%H:%M')}, org)
        giveaway = sql("SELECT event_id FROM collection_event WHERE organization_id = 4 AND event_type = 'Giveaway' ORDER BY event_id DESC LIMIT 1")
    giveaway = giveaway[0]['event_id']
    status, added = call(f'organization/events/{giveaway}/items/', 'POST', {'item_id': item['id']}, org)
    check('UC Manage Giveaway Distribution: organization item added to the giveaway', status == 201, status)
    status, _ = call(f'organization/events/{giveaway}/items/', 'POST', {'item_id': 13}, org)
    check('  items the club does not own are rejected', status == 400, status)
    status, _ = call(f'organization/events/{giveaway}/', 'PATCH', {'status': 'Active'}, org)
    check('  the giveaway is started', status == 200 and sql('SELECT status FROM collection_event WHERE event_id = %s', [giveaway])[0]['status'] == 'Active')
    status, _ = call(f"organization/event-items/{added['id']}/", 'PATCH', {'action': 'distribute'}, org)
    row = sql('SELECT ei.distribution_status, ei.distributed_at, i.status FROM event_item ei JOIN item i USING (item_id) WHERE event_item_id = %s', [added['id']])[0]
    check('  distributing marks the item Distributed and Completed', status == 200 and row['distribution_status'] == 'Distributed' and row['distributed_at'] and row['status'] == 'Completed')

    status, body = call('organization/', token=org)
    check('UC View Organization Activity History: events, items and reservations returned',
          status == 200 and body['events'] and body['reservations'] and body['eventItems'])
    status, body = call('activity-reports/', token=org)
    check('UC Generate Organization Activity Report: report includes distribution totals',
          status == 200 and body['metrics']['itemsDistributed'] >= 1 and body['scope'] == 'FAMU Environmental Club', body.get('metrics'))
    status, _ = call('activity-reports/', token=campus)
    check('  campus users cannot open organization reports', status == 403, status)
