"""Part 2 - Campus User and Department Representative: Arrange and Complete Exchange,
Participate in Collection Drives, Report Item or Exchange Problem, View Personal Reuse
History, Search and Receive Items for Department, Arrange Department Exchange,
View Department Reuse History, Report Problem."""
from datetime import datetime, timedelta

from final_common import RUN, call, check, login, sql

TITLE = 'Part 2: campus users and departments'


def run():
    giver, dept, campus, admin = login('campus3'), login('dept'), login('campus'), login('admin')
    category = sql("SELECT category_id FROM category WHERE name = 'Electronics'")[0]['category_id']
    title = f'Final demo monitor {RUN}'
    status, item = call('items/create/', 'POST', {
        'title': title, 'description': '24-inch monitor with HDMI cable.', 'category_id': category,
        'item_condition': 'Good', 'quantity': 1, 'pickup_location': 'Gibbs Hall lobby'}, giver)
    call(f"admin/pending-listings/{item['id']}/", 'PATCH', {'action': 'approve'}, admin)

    status, body = call(f'receive-items/?q={RUN}', token=dept)
    check('UC Search and Receive Items for Department: search finds the new listing',
          status == 200 and any(row['id'] == item['id'] for row in body['items']), status)
    status, body = call(f"receive-items/{item['id']}/reserve/", 'POST', {'note': 'For the CIS lab'}, dept)
    reservation = sql('SELECT reservation_id, receiver_organization_id, status FROM reservation WHERE item_id = %s', [item['id']])
    check('  reserved for the department in MySQL', status == 201 and reservation and reservation[0]['receiver_organization_id'] == 1, status)
    status, _ = call(f"receive-items/{item['id']}/reserve/", 'POST', {}, dept)
    check('  an item that is already reserved cannot be reserved again', status == 404, status)
    status, _ = call('receive-items/', token=campus)
    check('  campus users cannot receive items for a department', status == 403, status)

    reservation_id = reservation[0]['reservation_id']
    pickup = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%dT%H:%M')
    status, exchange = call('exchanges/', 'POST', {'reservation_id': reservation_id, 'pickup_time': pickup, 'pickup_location': 'Gibbs Hall lobby'}, giver)
    check('UC Arrange and Complete Exchange: giver schedules the pickup', status == 201, status)
    status, _ = call('exchanges/', 'POST', {'reservation_id': reservation_id, 'pickup_time': '2020-01-01T10:00', 'pickup_location': 'X'}, giver)
    check('  a pickup time in the past is rejected', status == 400, status)
    status, _ = call(f"exchanges/{exchange['id']}/confirm/", 'POST', {}, campus)
    check('  someone outside the exchange cannot confirm it', status == 403, status)
    status, body = call('exchanges/', token=dept)
    check('UC Arrange Department Exchange: department sees the scheduled pickup',
          any(row['exchangeId'] == exchange['id'] and not row['isGiver'] for row in body['exchanges']))
    call(f"exchanges/{exchange['id']}/confirm/", 'POST', {}, giver)
    status, body = call(f"exchanges/{exchange['id']}/confirm/", 'POST', {}, dept)
    row = sql('SELECT x.status AS x, r.status AS r, i.status AS i FROM exchange x JOIN reservation r USING (reservation_id) '
              'JOIN item i ON i.item_id = r.item_id WHERE x.exchange_id = %s', [exchange['id']])[0]
    check('  both confirmations complete the exchange, reservation and item', body.get('status') == 'Completed'
          and row == {'x': 'Completed', 'r': 'Completed', 'i': 'Completed'}, row)

    status, body = call('history/', token=dept)
    check('UC View Department Reuse History: received item listed', status == 200 and any(r['item'] == title for r in body['received']))
    status, body = call('history/', token=giver)
    check('UC View Personal Reuse History: given item listed', status == 200 and any(r['item'] == title for r in body['given']))

    status, body = call('events/', token=campus)
    drive = next(event for event in body['events'] if event['type'] == 'Collection Drive')
    status, donation = call(f"events/{drive['id']}/contribute/", 'POST', {
        'title': f'Desk lamp {RUN}', 'description': 'Working LED lamp.', 'category_id': category,
        'item_condition': 'Good', 'quantity': 1, 'pickup_location': 'Gibbs Hall lobby'}, campus)
    row = sql('SELECT distribution_status FROM event_item WHERE event_item_id = %s', [donation.get('id', 0)])
    check('UC Participate in Collection Drives: contribution stored as Pending', status == 201 and row and row[0]['distribution_status'] == 'Pending', status)
    giveaway = sql("SELECT event_id FROM collection_event WHERE event_type = 'Giveaway' LIMIT 1")[0]['event_id']
    status, _ = call(f'events/{giveaway}/contribute/', 'POST', {
        'title': 'x', 'description': 'x', 'category_id': category, 'item_condition': 'Good', 'quantity': 1, 'pickup_location': 'x'}, campus)
    check('  giveaways do not accept contributions', status == 400, status)
    status, body = call('admin/pending-listings/', token=admin)
    check('  drive donations stay out of the admin listing review queue', all(row['id'] != donation.get('itemId') for row in body['listings']))

    status, report = call('reports/submit/', 'POST', {'target_type': 'item', 'target_id': 13, 'reason': 'Item Not As Described', 'details': f'Wheel is broken {RUN}'}, campus)
    row = sql('SELECT reporter_user_id, item_id, status FROM report WHERE report_id = %s', [report.get('id', 0)])
    check('UC Report Item or Exchange Problem: item report stored as Open', status == 201 and row and row[0]['status'] == 'Open', status)
    status, _ = call('reports/submit/', 'POST', {'target_type': 'item', 'target_id': 13, 'reason': 'Made up reason', 'details': 'x'}, campus)
    check('  an unknown reason is rejected', status == 400, status)
    status, report = call('reports/submit/', 'POST', {'target_type': 'user', 'email': 'tyrell.jackson@famu.edu', 'reason': 'No-Show', 'details': f'Missed pickup {RUN}'}, dept)
    check('UC Report Problem (department): department reports an account', status == 201, status)
    status, body = call('reports/submit/', token=dept)
    check('  the reporter can follow their report status', any(r['id'] == report.get('id') for r in body['reports']))
    status, _ = call('reports/submit/', 'POST', {'target_type': 'item', 'target_id': 13, 'reason': 'Other', 'details': 'x'}, login('mod'))
    check('  moderators cannot file reports through this form', status == 403, status)
