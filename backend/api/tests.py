from datetime import datetime
from django.contrib.auth.hashers import check_password
from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory, force_authenticate
from unittest.mock import patch

from api.authentication import AuthenticatedAccount
from api.views import (
    DEMO_PASSWORD_HASH,
    ItemReservationView,
    LoginView,
    ReportQueueView,
    UserDirectoryView,
)
from api.workflows import AccountStatusView, CampusListingCreateView
from api.exchange_views import ExchangeCancelView, ProblemReportContextView


class DatabaseApiTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()

    def test_seeded_development_password_hash_is_valid(self):
        self.assertTrue(check_password('Rattler2026!', DEMO_PASSWORD_HASH))
        self.assertFalse(check_password('not-the-demo-password', DEMO_PASSWORD_HASH))

    @patch('api.views.query_one')
    def test_login_returns_the_role_from_the_database(self, query_one):
        query_one.return_value = {
            'id': 1,
            'first_name': 'Angela',
            'last_name': 'Brooks',
            'email': 'angela.brooks@famu.edu',
            'password_hash': DEMO_PASSWORD_HASH,
            'account_status': 'Active',
            'role': 'Administrator',
        }
        request = self.factory.post(
            '/api/auth/login/',
            {'email': 'angela.brooks@famu.edu', 'password': 'Rattler2026!'},
            format='json',
        )

        response = LoginView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['user']['role'], 'Administrator')
        self.assertTrue(response.data['token'])

    @patch('api.views.query_one')
    def test_login_rejects_an_incorrect_password(self, query_one):
        query_one.return_value = {
            'id': 10,
            'first_name': 'Jordan',
            'last_name': 'Davis',
            'email': 'jordan2.davis@famu.edu',
            'password_hash': DEMO_PASSWORD_HASH,
            'account_status': 'Active',
            'role': 'Campus User',
        }
        request = self.factory.post(
            '/api/auth/login/',
            {'email': 'jordan2.davis@famu.edu', 'password': 'wrong'},
            format='json',
        )

        response = LoginView.as_view()(request)

        self.assertEqual(response.status_code, 401)

    @patch('api.views.query_all')
    def test_campus_user_cannot_query_administrator_directory(self, query_all):
        request = self.factory.get('/api/users/')
        force_authenticate(
            request,
            user=AuthenticatedAccount(10, 'Jordan', 'Davis', 'jordan2.davis@famu.edu', 'Campus User', 'Active'),
        )

        response = UserDirectoryView.as_view()(request)

        self.assertEqual(response.status_code, 403)
        query_all.assert_not_called()

    @patch('api.views.check_restriction')
    @patch('api.views.connection')
    @patch('api.views.query_one', return_value={'item_id': 8})
    def test_campus_user_can_reserve_an_available_item(self, query_one, connection, check_restriction):
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.description = tuple(
            (name,)
            for name in ('reservation_id', 'item_id', 'item', 'status', 'reserved_at')
        )
        cursor.fetchone.return_value = (
            17,
            8,
            'Desk lamp',
            'Active',
            datetime(2026, 11, 16, 12, 0),
        )
        cursor.nextset.return_value = False
        request = self.factory.post('/api/items/8/reserve/', {}, format='json')
        force_authenticate(
            request,
            user=AuthenticatedAccount(10, 'Jordan', 'Davis', 'jordan2.davis@famu.edu', 'Campus User', 'Active'),
        )

        response = ItemReservationView.as_view()(request, item_id=8)

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['reservation']['itemTitle'], 'Desk lamp')
        cursor.execute.assert_called_once_with('CALL reserve_item(%s, %s, NULL, NULL)', [8, 10])

    @patch('api.views.query_one')
    def test_reservation_is_limited_to_campus_users(self, query_one):
        request = self.factory.post('/api/items/8/reserve/', {}, format='json')
        force_authenticate(
            request,
            user=AuthenticatedAccount(4, 'Robert', 'Hayes', 'robert.hayes@famu.edu', 'Department Representative', 'Active'),
        )

        response = ItemReservationView.as_view()(request, item_id=8)

        self.assertEqual(response.status_code, 403)
        query_one.assert_not_called()

    @patch('api.views.query_all')
    def test_user_search_uses_parameterized_filters(self, query_all):
        query_all.side_effect = [[], [{'role_name': 'Campus User'}]]
        request = self.factory.get('/api/users/?q=Jordan&role=Campus%20User')
        force_authenticate(
            request,
            user=AuthenticatedAccount(1, 'Angela', 'Brooks', 'angela.brooks@famu.edu', 'Administrator', 'Active'),
        )

        response = UserDirectoryView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(query_all.call_args_list[0].args[1], ['%Jordan%', '%Jordan%', 'Campus User'])

    @patch('api.views.query_all', return_value=[])
    def test_report_queue_filters_for_actionable_item_reports(self, query_all):
        request = self.factory.get('/api/reports/?status=queue&items_only=true')
        force_authenticate(
            request,
            user=AuthenticatedAccount(5, 'Marcus', 'Johnson', 'marcus.johnson@famu.edu', 'Community Moderator', 'Active'),
        )

        response = ReportQueueView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        query = query_all.call_args.args[0]
        self.assertIn("rp.status IN ('Open', 'Under Review')", query)
        self.assertIn('rp.item_id IS NOT NULL', query)
        self.assertIn('ownerReportedListingsCount', query)

    @patch('api.exchange_views.query_all')
    @patch('api.exchange_views.member_organization_ids', return_value=[0])
    def test_report_context_returns_selectable_targets(self, member_organization_ids, query_all):
        query_all.side_effect = [
            [{'id': 8, 'title': 'Desk lamp'}],
            [{'id': 3, 'title': 'Desk lamp'}],
            [{'id': 2, 'title': 'Fall drive'}],
        ]
        request = self.factory.get('/api/reports/context/')
        force_authenticate(
            request,
            user=AuthenticatedAccount(10, 'Jordan', 'Davis', 'jordan2.davis@famu.edu', 'Campus User', 'Active'),
        )

        response = ProblemReportContextView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['items'][0]['title'], 'Desk lamp')
        self.assertEqual(response.data['exchanges'][0]['id'], 3)
        self.assertIn('No-Show', response.data['reasons'])

    @patch('api.exchange_views.notify')
    @patch('api.exchange_views.connection')
    @patch('api.exchange_views.member_organization_ids', return_value=[0])
    @patch('api.exchange_views.query_one')
    def test_exchange_participant_can_cancel_scheduled_exchange(
        self,
        query_one,
        member_organization_ids,
        connection,
        notify,
    ):
        query_one.side_effect = [
            {'reservation_id': 17, 'status': 'Scheduled'},
            {
                'reservation_id': 17,
                'status': 'Active',
                'reserved_by_user_id': 11,
                'receiver_organization_id': None,
                'item_id': 8,
                'title': 'Desk lamp',
                'pickup_location': 'Student Union',
                'posted_by_user_id': 10,
                'owner_organization_id': None,
            },
        ]
        request = self.factory.post('/api/exchanges/3/cancel/', {}, format='json')
        force_authenticate(
            request,
            user=AuthenticatedAccount(10, 'Jordan', 'Davis', 'jordan2.davis@famu.edu', 'Campus User', 'Active'),
        )

        with patch('api.exchange_views.transaction.atomic'):
            response = ExchangeCancelView.as_view()(request, exchange_id=3)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['status'], 'Failed')
        cursor = connection.cursor.return_value.__enter__.return_value
        self.assertTrue(any("UPDATE exchange SET status = 'Failed'" in str(call.args[0]) for call in cursor.execute.call_args_list))


class WorkflowApiTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()

    @patch('api.workflows.check_restriction')
    @patch('api.workflows.connection')
    @patch('api.workflows.query_one')
    def test_listing_creation_respects_the_review_setting(self, query_one, connection, check_restriction):
        query_one.side_effect = [
            {'category_id': 3},
            {'email_verified_at': datetime(2026, 11, 16, 12, 0)},
            {'setting_value': 'false'},
        ]
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.lastrowid = 24
        request = self.factory.post(
            '/api/items/create/',
            {
                'title': 'Desk lamp',
                'description': 'Lightly used and working.',
                'category_id': 3,
                'item_condition': 'Good',
                'quantity': 1,
                'pickup_location': 'Student Union',
            },
            format='json',
        )
        force_authenticate(
            request,
            user=AuthenticatedAccount(10, 'Jordan', 'Davis', 'jordan2.davis@famu.edu', 'Campus User', 'Active'),
        )

        response = CampusListingCreateView.as_view()(request)

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data, {'id': 24, 'status': 'Available'})
        self.assertEqual(cursor.execute.call_args.args[1][-1], 'Available')

    @patch('api.workflows.transaction')
    @patch('api.workflows.connection')
    @patch('api.workflows.query_one')
    def test_administrator_can_deactivate_user_with_audit_context(self, query_one, connection, transaction):
        query_one.return_value = {'user_id': 16, 'account_status': 'Active'}
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.rowcount = 1
        request = self.factory.patch(
            '/api/users/16/status/',
            {
                'status': 'Deactivated',
                'justification': 'Repeatedly violated the campus resource policy.',
            },
            format='json',
        )
        force_authenticate(
            request,
            user=AuthenticatedAccount(
                1,
                'Angela',
                'Brooks',
                'angela.brooks@famu.edu',
                'Administrator',
                'Active',
            ),
        )

        response = AccountStatusView.as_view()(request, user_id=16)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {'id': 16, 'status': 'Deactivated'})
        sql_calls = [call.args for call in cursor.execute.call_args_list]
        self.assertIn(
            ('SET @actor_user_id = %s, @justification = %s', [1, 'Repeatedly violated the campus resource policy.']),
            sql_calls,
        )
        self.assertIn(('UPDATE user SET account_status = %s WHERE user_id = %s', ['Deactivated', 16]), sql_calls)
