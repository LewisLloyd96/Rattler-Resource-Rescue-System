"""Student Organization Representative use cases: organization listings, drive
donations, giveaway distribution and event status."""
from django.db import IntegrityError, connection, transaction
from django.urls import path
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from api.account_views import notify
from api.db import query_one
from api.permissions import IsStudentOrganizationRepresentative
from api.workflows import DepartmentListingView, _organization_for_user


class OrganizationListingView(DepartmentListingView):
    """List Organization Items: create and edit listings owned by the student organization."""
    permission_classes = [IsAuthenticated, IsStudentOrganizationRepresentative]
    organization_type = 'Student Organization'


# action -> (statuses it can start from, new distribution status)
DONATION_ACTIONS = {
    'accept': ({'Pending'}, 'Accepted'),
    'reject': ({'Pending'}, 'Rejected'),
    'make_available': ({'Accepted'}, 'Available'),
    'distribute': ({'Accepted', 'Available'}, 'Distributed'),
}


class EventItemView(APIView):
    """Manage Drive Donations and Manage Giveaway Distribution."""
    permission_classes = [IsAuthenticated, IsStudentOrganizationRepresentative]

    def patch(self, request, event_item_id):
        action = request.data.get('action')
        if action not in DONATION_ACTIONS:
            raise ValidationError({'action': 'Choose accept, reject, make_available or distribute.'})
        organization = _organization_for_user(request.user, 'Student Organization')
        allowed, new_status = DONATION_ACTIONS[action]
        with transaction.atomic(), connection.cursor() as cursor:
            row = query_one(
                """
                SELECT ei.event_item_id, ei.item_id, ei.contributor_user_id, ei.distribution_status,
                       e.organization_id, e.title AS event, i.title, i.status AS item_status
                FROM event_item ei
                JOIN collection_event e ON e.event_id = ei.event_id
                JOIN item i ON i.item_id = ei.item_id
                WHERE ei.event_item_id = %s
                FOR UPDATE
                """,
                [event_item_id],
            )
            if not row or row['organization_id'] != organization['id']:
                raise NotFound('Event item not found for your organization.')
            if row['distribution_status'] not in allowed:
                raise ValidationError(f"An item that is {row['distribution_status'].lower()} cannot be changed that way.")
            if action == 'distribute' and row['item_status'] == 'Reserved':
                raise ValidationError('This item is reserved through the exchange; complete that exchange instead.')

            timestamps = {
                'accept': ', received_at = COALESCE(received_at, CURRENT_TIMESTAMP)',
                'make_available': ', received_at = COALESCE(received_at, CURRENT_TIMESTAMP)',
                'distribute': ', distributed_at = CURRENT_TIMESTAMP',
            }.get(action, '')
            cursor.execute(
                f'UPDATE event_item SET distribution_status = %s{timestamps} WHERE event_item_id = %s',
                [new_status, event_item_id],
            )
            item_updates = {
                'accept': ("owner_organization_id = %s", [organization['id']]),
                'reject': ("status = 'Removed'", []),
                'make_available': ("owner_organization_id = %s, status = 'Available'", [organization['id']]),
                'distribute': ("status = 'Completed'", []),
            }[action]
            cursor.execute(f'UPDATE item SET {item_updates[0]} WHERE item_id = %s', [*item_updates[1], row['item_id']])
            if action in {'accept', 'reject'}:
                notify(row['contributor_user_id'], 'Drive Donation',
                       f"{organization['name']} {'accepted' if action == 'accept' else 'declined'} your donation \"{row['title']}\" for {row['event']}.")
        return Response({'id': event_item_id, 'status': new_status})


class GiveawayItemSerializer(serializers.Serializer):
    item_id = serializers.IntegerField(min_value=1)


class GiveawayItemsView(APIView):
    """Manage Giveaway Distribution: add organization inventory to a giveaway."""
    permission_classes = [IsAuthenticated, IsStudentOrganizationRepresentative]

    def post(self, request, event_id):
        serializer = GiveawayItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item_id = serializer.validated_data['item_id']
        organization = _organization_for_user(request.user, 'Student Organization')
        event = query_one(
            'SELECT event_type, status FROM collection_event WHERE event_id = %s AND organization_id = %s',
            [event_id, organization['id']],
        )
        if not event:
            raise NotFound('Event not found for your organization.')
        if event['event_type'] != 'Giveaway' or event['status'] not in {'Planned', 'Active'}:
            raise ValidationError('Items can only be added to a planned or active giveaway.')
        if not query_one(
            """
            SELECT item_id FROM item
            WHERE item_id = %s AND owner_organization_id = %s AND status IN ('Available', 'Pending Review')
            """,
            [item_id, organization['id']],
        ):
            raise ValidationError({'item_id': 'Choose an unreserved item owned by your organization.'})
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO event_item (event_id, item_id, contributor_user_id, distribution_status, received_at)
                    VALUES (%s, %s, %s, 'Available', CURRENT_TIMESTAMP)
                    """,
                    [event_id, item_id, request.user.id],
                )
                event_item_id = cursor.lastrowid
        except IntegrityError as error:
            raise ValidationError({'item_id': 'That item is already part of an event.'}) from error
        return Response({'id': event_item_id, 'status': 'Available'}, status=status.HTTP_201_CREATED)


class EventStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=['Planned', 'Active', 'Completed', 'Cancelled'])


class EventStatusView(APIView):
    """Start, finish or cancel a drive or giveaway."""
    permission_classes = [IsAuthenticated, IsStudentOrganizationRepresentative]

    def patch(self, request, event_id):
        serializer = EventStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_status = serializer.validated_data['status']
        organization = _organization_for_user(request.user, 'Student Organization')
        event = query_one(
            'SELECT status FROM collection_event WHERE event_id = %s AND organization_id = %s',
            [event_id, organization['id']],
        )
        if not event:
            raise NotFound('Event not found for your organization.')
        if event['status'] in {'Completed', 'Cancelled'}:
            raise ValidationError(f"This event is already {event['status'].lower()}.")
        with connection.cursor() as cursor:
            cursor.execute('UPDATE collection_event SET status = %s WHERE event_id = %s', [new_status, event_id])
        return Response({'id': event_id, 'status': new_status})


urlpatterns = [
    path('organization/listings/', OrganizationListingView.as_view(), name='organization-listing-create'),
    path('organization/listings/<int:item_id>/', OrganizationListingView.as_view(), name='organization-listing-edit'),
    path('organization/event-items/<int:event_item_id>/', EventItemView.as_view(), name='organization-event-item'),
    path('organization/events/<int:event_id>/', EventStatusView.as_view(), name='organization-event-status'),
    path('organization/events/<int:event_id>/items/', GiveawayItemsView.as_view(), name='organization-giveaway-items'),
]
