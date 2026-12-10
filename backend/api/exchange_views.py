"""Campus User and Department Representative use cases: arranging and completing
exchanges, collection-drive contributions, problem reports, reuse history and
receiving items on behalf of a department or organization."""
from django.db import IntegrityError, OperationalError, connection, transaction
from django.urls import path
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from api.account_views import notify
from api.db import query_all, query_one
from api.permissions import IsCampusUser
from api.restrictions import check_restriction
from api.workflows import ListingCreateSerializer, _organization_for_user, active_listing_category

EXCHANGE_ROLES = {'Campus User', 'Department Representative', 'Student Organization Representative'}
REPRESENTATIVE_TYPES = {
    'Department Representative': 'Department',
    'Student Organization Representative': 'Student Organization',
}
REPORT_REASONS = [
    'Item Not As Described', 'Inaccurate Description', 'Prohibited Item', 'No-Show',
    'Unsafe Exchange', 'Suspicious Activity', 'Misleading Event Information', 'Harassment', 'Other',
]


class CanExchange(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role in EXCHANGE_ROLES)


class IsRepresentative(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role in REPRESENTATIVE_TYPES)


def member_organization_ids(user):
    rows = query_all('SELECT organization_id FROM organization_member WHERE user_id = %s AND is_active = TRUE', [user.id])
    return [row['organization_id'] for row in rows] or [0]


def rule_error(error):
    """Turn a trigger SIGNAL (MySQL error 1644) into a readable validation error."""
    if error.args and error.args[0] == 1644:
        detail = str(error.args[1])
        return ValidationError(detail[len('Rule: '):] if detail.startswith('Rule: ') else detail)
    return None


def reservation_sides(reservation_id, user):
    """Return the reservation and which side(s) of the exchange the user is on."""
    reservation = query_one(
        """
        SELECT r.reservation_id, r.status, r.reserved_by_user_id, r.receiver_organization_id,
               i.item_id, i.title, i.pickup_location, i.posted_by_user_id, i.owner_organization_id
        FROM reservation r JOIN item i ON i.item_id = r.item_id
        WHERE r.reservation_id = %s
        """,
        [reservation_id],
    )
    if not reservation:
        raise NotFound('Reservation not found.')
    orgs = member_organization_ids(user)
    giver = reservation['posted_by_user_id'] == user.id or reservation['owner_organization_id'] in orgs
    receiver = reservation['reserved_by_user_id'] == user.id or reservation['receiver_organization_id'] in orgs
    if not giver and not receiver:
        raise PermissionDenied('Only the giver and the receiver can manage this exchange.')
    return reservation, giver, receiver


class ExchangeScheduleSerializer(serializers.Serializer):
    reservation_id = serializers.IntegerField(min_value=1)
    pickup_time = serializers.DateTimeField()
    pickup_location = serializers.CharField(max_length=200)

    def validate_pickup_time(self, value):
        value = timezone.make_naive(value) if timezone.is_aware(value) else value
        if value < timezone.localtime().replace(tzinfo=None, second=0, microsecond=0):
            raise serializers.ValidationError('Choose a pickup time in the future.')
        return value


class ExchangesView(APIView):
    """Arrange and Complete Exchange / Arrange Department Exchange / Manage Organization Exchanges."""
    permission_classes = [IsAuthenticated, CanExchange]

    def get(self, request):
        orgs = member_organization_ids(request.user)
        marks = ', '.join(['%s'] * len(orgs))
        rows = query_all(
            f"""
            SELECT r.reservation_id AS reservationId, r.status AS reservationStatus,
                   r.reserved_at AS reservedAt, r.pickup_note AS note,
                   i.item_id AS itemId, i.title AS itemTitle, i.pickup_location AS itemLocation,
                   COALESCE(oo.name, CONCAT(g.first_name, ' ', g.last_name)) AS giver,
                   COALESCE(ro.name, CONCAT(u.first_name, ' ', u.last_name)) AS receiver,
                   (i.posted_by_user_id = %s OR i.owner_organization_id IN ({marks})) AS isGiver,
                   x.exchange_id AS exchangeId, x.pickup_time AS pickupTime,
                   x.pickup_location AS pickupLocation, x.status AS exchangeStatus,
                   x.giver_confirmed_at AS giverConfirmedAt, x.receiver_confirmed_at AS receiverConfirmedAt,
                   x.completed_at AS completedAt
            FROM reservation r
            JOIN item i ON i.item_id = r.item_id
            JOIN user g ON g.user_id = i.posted_by_user_id
            JOIN user u ON u.user_id = r.reserved_by_user_id
            LEFT JOIN organization oo ON oo.organization_id = i.owner_organization_id
            LEFT JOIN organization ro ON ro.organization_id = r.receiver_organization_id
            LEFT JOIN exchange x ON x.reservation_id = r.reservation_id
            WHERE r.status IN ('Pending', 'Active', 'Completed')
              AND (i.posted_by_user_id = %s OR r.reserved_by_user_id = %s
                   OR i.owner_organization_id IN ({marks}) OR r.receiver_organization_id IN ({marks}))
            ORDER BY FIELD(r.status, 'Active', 'Pending', 'Completed'), r.reserved_at DESC
            """,
            [request.user.id, *orgs, request.user.id, request.user.id, *orgs, *orgs],
        )
        for row in rows:
            row['isGiver'] = bool(row['isGiver'])
        return Response({'exchanges': rows})

    def post(self, request):
        serializer = ExchangeScheduleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        with transaction.atomic(), connection.cursor() as cursor:
            reservation, giver, _ = reservation_sides(values['reservation_id'], request.user)
            if reservation['status'] not in {'Pending', 'Active'}:
                raise ValidationError('Only open reservations can be scheduled for pickup.')
            existing = query_one('SELECT exchange_id, status FROM exchange WHERE reservation_id = %s FOR UPDATE', [reservation['reservation_id']])
            if existing and existing['status'] != 'Scheduled':
                raise ValidationError(f"This exchange is already {existing['status'].lower()}.")
            if existing:
                cursor.execute(
                    """
                    UPDATE exchange SET pickup_time = %s, pickup_location = %s,
                           giver_confirmed_at = NULL, receiver_confirmed_at = NULL
                    WHERE exchange_id = %s
                    """,
                    [values['pickup_time'], values['pickup_location'], existing['exchange_id']],
                )
                exchange_id = existing['exchange_id']
            else:
                cursor.execute(
                    'INSERT INTO exchange (reservation_id, pickup_time, pickup_location) VALUES (%s, %s, %s)',
                    [reservation['reservation_id'], values['pickup_time'], values['pickup_location']],
                )
                exchange_id = cursor.lastrowid
            if reservation['status'] == 'Pending':
                cursor.execute("UPDATE reservation SET status = 'Active' WHERE reservation_id = %s", [reservation['reservation_id']])
            other = reservation['reserved_by_user_id'] if giver else reservation['posted_by_user_id']
            notify(other, 'Exchange Scheduled',
                   f"Pickup for \"{reservation['title']}\" is set for {values['pickup_time']:%b %d, %Y %I:%M %p} at {values['pickup_location']}.")
        return Response({'id': exchange_id, 'status': 'Scheduled'}, status=status.HTTP_201_CREATED)


class ExchangeConfirmView(APIView):
    permission_classes = [IsAuthenticated, CanExchange]

    def post(self, request, exchange_id):
        with transaction.atomic(), connection.cursor() as cursor:
            exchange = query_one('SELECT reservation_id, status FROM exchange WHERE exchange_id = %s FOR UPDATE', [exchange_id])
            if not exchange:
                raise NotFound('Exchange not found.')
            reservation, giver, receiver = reservation_sides(exchange['reservation_id'], request.user)
            if exchange['status'] != 'Scheduled':
                raise ValidationError(f"This exchange is {exchange['status'].lower()} and cannot be confirmed.")
            columns = (['giver_confirmed_at'] if giver else []) + (['receiver_confirmed_at'] if receiver else [])
            assignments = ', '.join(f'{column} = COALESCE({column}, CURRENT_TIMESTAMP)' for column in columns)
            cursor.execute(f'UPDATE exchange SET {assignments} WHERE exchange_id = %s', [exchange_id])
            result = query_one('SELECT status FROM exchange WHERE exchange_id = %s', [exchange_id])
            other = reservation['reserved_by_user_id'] if giver else reservation['posted_by_user_id']
            if result['status'] == 'Completed':
                for user_id in {reservation['reserved_by_user_id'], reservation['posted_by_user_id']}:
                    notify(user_id, 'Exchange Completed', f"The exchange for \"{reservation['title']}\" is complete. Thank you for reusing!")
            else:
                notify(other, 'Exchange Update', f"The other side confirmed the handover of \"{reservation['title']}\". Confirm it to complete the exchange.")
        return Response({'id': exchange_id, 'status': result['status']})


class ExchangeCancelView(APIView):
    """Cancel a scheduled exchange and release the reservation."""
    permission_classes = [IsAuthenticated, CanExchange]

    def post(self, request, exchange_id):
        with transaction.atomic(), connection.cursor() as cursor:
            exchange = query_one(
                'SELECT reservation_id, status FROM exchange WHERE exchange_id = %s FOR UPDATE',
                [exchange_id],
            )
            if not exchange:
                raise NotFound('Exchange not found.')
            reservation, _, _ = reservation_sides(exchange['reservation_id'], request.user)
            if exchange['status'] != 'Scheduled':
                raise ValidationError(f"This exchange is {exchange['status'].lower()} and cannot be cancelled.")
            cursor.execute("UPDATE exchange SET status = 'Failed' WHERE exchange_id = %s", [exchange_id])
            cursor.execute(
                "UPDATE reservation SET status = 'Cancelled' WHERE reservation_id = %s",
                [exchange['reservation_id']],
            )
            notify(
                reservation['posted_by_user_id'],
                'Exchange Cancelled',
                f"The exchange for \"{reservation['title']}\" was cancelled.",
            )
            notify(
                reservation['reserved_by_user_id'],
                'Exchange Cancelled',
                f"The exchange for \"{reservation['title']}\" was cancelled.",
            )
        return Response({'id': exchange_id, 'status': 'Failed'})


class ProblemReportSerializer(serializers.Serializer):
    target_type = serializers.ChoiceField(choices=['item', 'exchange', 'event', 'user'])
    target_id = serializers.IntegerField(min_value=1, required=False)
    email = serializers.EmailField(required=False)
    reason = serializers.ChoiceField(choices=REPORT_REASONS)
    details = serializers.CharField(max_length=5000)

    def validate(self, attrs):
        if attrs['target_type'] == 'user' and not attrs.get('email'):
            raise serializers.ValidationError({'email': 'Enter the email of the account you are reporting.'})
        if attrs['target_type'] != 'user' and not attrs.get('target_id'):
            raise serializers.ValidationError({'target_id': 'Choose what you are reporting.'})
        return attrs


class ProblemReportView(APIView):
    """Report Item or Exchange Problem / Report Problem (department)."""
    permission_classes = [IsAuthenticated, CanExchange]

    def get(self, request):
        reports = query_all(
            """
            SELECT rp.report_id AS id, rp.reason, rp.details, rp.status, rp.created_at AS createdAt,
                   COALESCE(CONCAT('Listing: ', i.title), CONCAT('Event: ', ev.title),
                            CONCAT('Exchange #', rp.exchange_id),
                            CONCAT('User: ', tu.first_name, ' ', tu.last_name)) AS target,
                   mc.resolution
            FROM report rp
            LEFT JOIN item i ON i.item_id = rp.item_id
            LEFT JOIN collection_event ev ON ev.event_id = rp.event_id
            LEFT JOIN user tu ON tu.user_id = rp.reported_user_id
            LEFT JOIN moderation_case mc ON mc.report_id = rp.report_id
            WHERE rp.reporter_user_id = %s
            ORDER BY rp.created_at DESC, rp.report_id DESC
            """,
            [request.user.id],
        )
        return Response({'reports': reports, 'reasons': REPORT_REASONS})

    def post(self, request):
        serializer = ProblemReportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        target_type = values['target_type']
        columns = {'reported_user_id': None, 'reported_organization_id': None,
                   'item_id': None, 'exchange_id': None, 'event_id': None}
        with transaction.atomic(), connection.cursor() as cursor:
            if target_type == 'item':
                item = query_one('SELECT item_id, posted_by_user_id, owner_organization_id FROM item WHERE item_id = %s', [values['target_id']])
                if not item:
                    raise ValidationError({'target_id': 'That listing does not exist.'})
                if item['posted_by_user_id'] == request.user.id:
                    raise ValidationError({'target_id': 'You cannot report your own listing.'})
                columns.update(item_id=item['item_id'], reported_user_id=item['posted_by_user_id'],
                               reported_organization_id=item['owner_organization_id'])
            elif target_type == 'exchange':
                exchange = query_one('SELECT exchange_id, reservation_id, status FROM exchange WHERE exchange_id = %s', [values['target_id']])
                if not exchange:
                    raise ValidationError({'target_id': 'That exchange does not exist.'})
                reservation, giver, _ = reservation_sides(exchange['reservation_id'], request.user)
                columns.update(exchange_id=exchange['exchange_id'],
                               reported_user_id=reservation['reserved_by_user_id'] if giver else reservation['posted_by_user_id'])
                if exchange['status'] == 'Scheduled':
                    cursor.execute("UPDATE exchange SET status = 'Disputed' WHERE exchange_id = %s", [exchange['exchange_id']])
            elif target_type == 'event':
                event = query_one('SELECT event_id, organization_id FROM collection_event WHERE event_id = %s', [values['target_id']])
                if not event:
                    raise ValidationError({'target_id': 'That collection event does not exist.'})
                columns.update(event_id=event['event_id'], reported_organization_id=event['organization_id'])
            else:
                user = query_one('SELECT user_id FROM user WHERE LOWER(email) = %s', [values['email'].strip().lower()])
                if not user:
                    raise ValidationError({'email': 'No account uses that email.'})
                if user['user_id'] == request.user.id:
                    raise ValidationError({'email': 'You cannot report yourself.'})
                columns['reported_user_id'] = user['user_id']
            cursor.execute(
                """
                INSERT INTO report (reporter_user_id, reported_user_id, reported_organization_id,
                                    item_id, exchange_id, event_id, reason, details)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                [request.user.id, *columns.values(), values['reason'], values['details'].strip()],
            )
            report_id = cursor.lastrowid
            notify(request.user.id, 'Report Received', f'Report #{report_id} was sent to the community moderators.')
        return Response({'id': report_id, 'status': 'Open'}, status=status.HTTP_201_CREATED)


class ProblemReportContextView(APIView):
    """Provide report targets the current account is allowed to select."""
    permission_classes = [IsAuthenticated, CanExchange]

    def get(self, request):
        orgs = member_organization_ids(request.user)
        org_marks = ', '.join(['%s'] * len(orgs))
        items = query_all(
            f"""
            SELECT i.item_id AS id, i.title
            FROM item i
            WHERE i.posted_by_user_id <> %s
              AND i.status IN ('Available', 'Reserved', 'Pending Review')
              AND (i.owner_organization_id IS NULL OR i.owner_organization_id NOT IN ({org_marks}))
            ORDER BY i.created_at DESC
            LIMIT 100
            """,
            [request.user.id, *orgs],
        )
        exchanges = query_all(
            f"""
            SELECT x.exchange_id AS id, i.title
            FROM exchange x
            JOIN reservation r ON r.reservation_id = x.reservation_id
            JOIN item i ON i.item_id = r.item_id
            WHERE i.posted_by_user_id = %s OR r.reserved_by_user_id = %s
               OR i.owner_organization_id IN ({org_marks}) OR r.receiver_organization_id IN ({org_marks})
            ORDER BY x.exchange_id DESC
            LIMIT 100
            """,
            [request.user.id, request.user.id, *orgs, *orgs],
        )
        events = query_all(
            f"""
            SELECT e.event_id AS id, e.title
            FROM collection_event e
            JOIN organization o ON o.organization_id = e.organization_id
            WHERE o.status = 'Approved'
              AND (o.organization_id IN ({org_marks}) OR e.status IN ('Planned', 'Active'))
            ORDER BY e.start_at DESC
            LIMIT 100
            """,
            [*orgs],
        )
        return Response({'items': items, 'exchanges': exchanges, 'events': events, 'reasons': REPORT_REASONS})


class ReuseHistoryView(APIView):
    """View Personal Reuse History / View Department (or Organization) Reuse History."""
    permission_classes = [IsAuthenticated, CanExchange]

    def get(self, request):
        organization = None
        if request.user.role in REPRESENTATIVE_TYPES:
            organization = _organization_for_user(request.user, REPRESENTATIVE_TYPES[request.user.role])
            received_filter, given_filter, params = 'r.receiver_organization_id = %s', 'i.owner_organization_id = %s', [organization['id']]
        else:
            received_filter = 'r.reserved_by_user_id = %s AND r.receiver_organization_id IS NULL'
            given_filter = 'i.posted_by_user_id = %s AND i.owner_organization_id IS NULL'
            params = [request.user.id]
        select = """
            SELECT r.reservation_id AS reservationId, i.title AS item, c.name AS category,
                   i.estimated_value AS estimatedValue,
                   COALESCE(x.completed_at, r.reserved_at) AS completedAt,
                   COALESCE(oo.name, CONCAT(g.first_name, ' ', g.last_name)) AS giver,
                   COALESCE(ro.name, CONCAT(u.first_name, ' ', u.last_name)) AS receiver
            FROM reservation r
            JOIN item i ON i.item_id = r.item_id
            JOIN category c ON c.category_id = i.category_id
            JOIN user g ON g.user_id = i.posted_by_user_id
            JOIN user u ON u.user_id = r.reserved_by_user_id
            LEFT JOIN organization oo ON oo.organization_id = i.owner_organization_id
            LEFT JOIN organization ro ON ro.organization_id = r.receiver_organization_id
            LEFT JOIN exchange x ON x.reservation_id = r.reservation_id
            WHERE r.status = 'Completed' AND {where}
            ORDER BY completedAt DESC
        """
        received = query_all(select.format(where=received_filter), params)
        given = query_all(select.format(where=given_filter), params)
        donations = [] if organization else query_all(
            """
            SELECT ei.event_item_id AS id, i.title AS item, e.title AS event, o.name AS organization,
                   ei.distribution_status AS status, ei.received_at AS receivedAt
            FROM event_item ei
            JOIN item i ON i.item_id = ei.item_id
            JOIN collection_event e ON e.event_id = ei.event_id
            JOIN organization o ON o.organization_id = e.organization_id
            WHERE ei.contributor_user_id = %s
            ORDER BY ei.event_item_id DESC
            """,
            [request.user.id],
        )
        value = sum((row['estimatedValue'] or 0) for row in received + given)
        return Response({
            'scope': organization['name'] if organization else 'Personal',
            'received': received,
            'given': given,
            'donations': donations,
            'totals': {
                'itemsReceived': len(received),
                'itemsGiven': len(given),
                'driveDonations': len(donations),
                'estimatedValue': round(value, 2),
            },
        })


class ReceiveItemsView(APIView):
    """Search and Receive Items for Department / Reserve or Receive Items for Organization."""
    permission_classes = [IsAuthenticated, IsRepresentative]

    def organization(self, request):
        return _organization_for_user(request.user, REPRESENTATIVE_TYPES[request.user.role])

    def get(self, request):
        organization = self.organization(request)
        where = ['(i.owner_organization_id IS NULL OR i.owner_organization_id <> %s)', 'i.posted_by_user_id <> %s']
        params = [organization['id'], request.user.id]
        search = request.query_params.get('q', '').strip()
        if search:
            where.append('(v.title LIKE %s OR v.description LIKE %s OR v.category LIKE %s OR v.owner_name LIKE %s)')
            params.extend([f'%{search}%'] * 4)
        category = request.query_params.get('category', '').strip()
        if category:
            where.append('v.category = %s')
            params.append(category)
        items = query_all(
            f"""
            SELECT v.item_id AS id, v.title, v.description, v.category, v.item_condition AS `condition`,
                   v.quantity, v.pickup_location AS location, v.owner_name AS owner, v.owner_type AS ownerType,
                   v.main_photo AS mainPhoto
            FROM v_available_items v JOIN item i ON i.item_id = v.item_id
            WHERE {' AND '.join(where)}
            ORDER BY v.created_at DESC
            """,
            params,
        )
        categories = [row['name'] for row in query_all('SELECT name FROM category WHERE is_active = TRUE ORDER BY name')]
        return Response({'organization': organization, 'items': items, 'categories': categories})

    def post(self, request, item_id):
        check_restriction(request.user.id, 'Reservation Restriction')
        organization = self.organization(request)
        note = str(request.data.get('note', '')).strip()[:1000] or None
        if not query_one('SELECT item_id FROM v_available_items WHERE item_id = %s', [item_id]):
            raise NotFound('This item is no longer available.')
        try:
            with connection.cursor() as cursor:
                cursor.execute('CALL reserve_item(%s, %s, %s, %s)', [item_id, request.user.id, organization['id'], note])
                row = cursor.fetchone()
                columns = [column[0] for column in cursor.description or ()]
                while cursor.nextset():
                    pass
        except OperationalError as error:
            raise (rule_error(error) or error) from error
        except IntegrityError as error:
            raise ValidationError('This item is no longer available to reserve.') from error
        reservation = dict(zip(columns, row))
        return Response({'id': reservation['reservation_id'], 'status': reservation['status'],
                         'receivedFor': organization['name']}, status=status.HTTP_201_CREATED)


class CollectionDrivesView(APIView):
    """Participate in Collection Drives: see open drives and contribute an item."""
    permission_classes = [IsAuthenticated, IsCampusUser]

    def get(self, request):
        events = query_all(
            """
            SELECT e.event_id AS id, e.title, e.event_type AS type, e.status, e.location,
                   e.description, e.participation_instructions AS instructions,
                   e.start_at AS startAt, e.end_at AS endAt, o.name AS organization,
                   (SELECT GROUP_CONCAT(c.name ORDER BY c.name SEPARATOR ', ')
                      FROM event_category ec JOIN category c ON c.category_id = ec.category_id
                     WHERE ec.event_id = e.event_id) AS acceptedCategories
            FROM collection_event e JOIN organization o ON o.organization_id = e.organization_id
            WHERE e.status IN ('Planned', 'Active') AND o.status = 'Approved'
            ORDER BY e.start_at
            """
        )
        contributions = query_all(
            """
            SELECT ei.event_item_id AS id, ei.event_id AS eventId, i.title AS item, e.title AS event,
                   ei.distribution_status AS status
            FROM event_item ei
            JOIN item i ON i.item_id = ei.item_id
            JOIN collection_event e ON e.event_id = ei.event_id
            WHERE ei.contributor_user_id = %s
            ORDER BY ei.event_item_id DESC
            """,
            [request.user.id],
        )
        return Response({'events': events, 'contributions': contributions})

    def post(self, request, event_id):
        check_restriction(request.user.id, 'Listing Restriction')
        serializer = ListingCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        active_listing_category(values['category_id'])
        if query_one('SELECT email_verified_at FROM user WHERE user_id = %s', [request.user.id])['email_verified_at'] is None:
            raise PermissionDenied('Verify your campus email before contributing to a drive.')
        event = query_one(
            """
            SELECT e.event_id, e.title, e.event_type, e.status, e.created_by_user_id
            FROM collection_event e JOIN organization o ON o.organization_id = e.organization_id
            WHERE e.event_id = %s AND o.status = 'Approved'
            """,
            [event_id],
        )
        if not event:
            raise NotFound('Collection event not found.')
        if event['event_type'] != 'Collection Drive' or event['status'] not in {'Planned', 'Active'}:
            raise ValidationError('Contributions are only accepted for planned or active collection drives.')
        accepted_categories = query_all(
            'SELECT category_id FROM event_category WHERE event_id = %s',
            [event_id],
        )
        if accepted_categories and values['category_id'] not in {
            row['category_id'] for row in accepted_categories
        }:
            raise ValidationError({
                'category_id': 'Choose a category accepted by this collection drive.',
            })
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO item (posted_by_user_id, category_id, title, description, item_condition,
                                  quantity, pickup_location, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'Pending Review')
                """,
                [request.user.id, values['category_id'], values['title'], values['description'],
                 values['item_condition'], values['quantity'], values['pickup_location']],
            )
            item_id = cursor.lastrowid
            cursor.execute(
                'INSERT INTO event_item (event_id, item_id, contributor_user_id) VALUES (%s, %s, %s)',
                [event_id, item_id, request.user.id],
            )
            event_item_id = cursor.lastrowid
            if values.get('image_url'):
                cursor.execute(
                    'INSERT INTO item_image (item_id, image_url, display_order) VALUES (%s, %s, 1)',
                    [item_id, values['image_url']],
                )
            notify(event['created_by_user_id'], 'Drive Donation',
                   f"{request.user.first_name} {request.user.last_name} offered \"{values['title']}\" to {event['title']}.")
        return Response({'id': event_item_id, 'itemId': item_id, 'status': 'Pending'}, status=status.HTTP_201_CREATED)


urlpatterns = [
    path('exchanges/', ExchangesView.as_view(), name='exchanges'),
    path('exchanges/<int:exchange_id>/confirm/', ExchangeConfirmView.as_view(), name='exchange-confirm'),
    path('exchanges/<int:exchange_id>/cancel/', ExchangeCancelView.as_view(), name='exchange-cancel'),
    path('reports/submit/', ProblemReportView.as_view(), name='report-submit'),
    path('reports/context/', ProblemReportContextView.as_view(), name='report-context'),
    path('history/', ReuseHistoryView.as_view(), name='reuse-history'),
    path('receive-items/', ReceiveItemsView.as_view(), name='receive-items'),
    path('receive-items/<int:item_id>/reserve/', ReceiveItemsView.as_view(), name='receive-item-reserve'),
    path('events/', CollectionDrivesView.as_view(), name='collection-drives'),
    path('events/<int:event_id>/contribute/', CollectionDrivesView.as_view(), name='collection-drive-contribute'),
]
