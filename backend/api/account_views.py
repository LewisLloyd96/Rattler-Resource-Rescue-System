"""All-role use cases: registration, profile management, notifications and search."""
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core import signing
from django.core.exceptions import ValidationError as DjangoValidationError
from django.urls import path
from django.db import IntegrityError, connection, transaction
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from api.db import query_all, query_one


VERIFY_SALT = 'rattler-resource-rescue.verify-email'
VERIFY_MAX_AGE_SECONDS = 48 * 60 * 60


def notify(user_id, notification_type, message):
    """Store an in-app notification for a user."""
    with connection.cursor() as cursor:
        cursor.execute(
            'INSERT INTO notification (user_id, notification_type, message) VALUES (%s, %s, %s)',
            [user_id, notification_type[:50], message],
        )


def check_new_password(password, user=None):
    try:
        validate_password(password, user=user)
    except DjangoValidationError as error:
        raise ValidationError({'password': list(error.messages)}) from error
    if not any(char.isalpha() for char in password) or not any(char.isdigit() for char in password):
        raise ValidationError({'password': 'Use at least 8 characters with both letters and numbers.'})


class RegisterSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=80)
    last_name = serializers.CharField(max_length=80)
    email = serializers.EmailField(max_length=255)
    password = serializers.CharField(min_length=8, max_length=128, trim_whitespace=False)


class RegisterView(APIView):
    """Account Registration: anyone with a campus email can create a Campus User account."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        email = values['email'].strip().lower()
        domain = query_one("SELECT setting_value FROM system_setting WHERE setting_key = 'campus_email_domain'")
        campus_domain = (domain['setting_value'] if domain else 'famu.edu').lower()
        if not email.endswith('@' + campus_domain):
            raise ValidationError({'email': f'Use your @{campus_domain} campus email address.'})
        check_new_password(values['password'])
        if query_one('SELECT user_id FROM user WHERE LOWER(email) = %s', [email]):
            raise ValidationError({'email': 'An account already uses that email. Sign in instead.'})

        try:
            with transaction.atomic(), connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO user (role_id, first_name, last_name, email, password_hash)
                    SELECT role_id, %s, %s, %s, %s FROM role WHERE role_name = 'Campus User'
                    """,
                    [values['first_name'].strip(), values['last_name'].strip(), email,
                     make_password(values['password'])],
                )
                user_id = cursor.lastrowid
                notify(user_id, 'Welcome', 'Welcome to Rattler Resource Rescue! Verify your campus email to list and reserve items.')
        except IntegrityError as error:
            raise ValidationError({'email': 'An account already uses that email. Sign in instead.'}) from error

        # In production this token is emailed as a link; the demo returns it so it can be opened directly.
        token = signing.dumps({'user_id': user_id, 'email': email}, salt=VERIFY_SALT)
        return Response(
            {'id': user_id, 'email': email, 'role': 'Campus User', 'verificationToken': token},
            status=status.HTTP_201_CREATED,
        )


class VerifyEmailView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        try:
            payload = signing.loads(str(request.data.get('token', '')), salt=VERIFY_SALT, max_age=VERIFY_MAX_AGE_SECONDS)
        except signing.BadSignature as error:
            raise ValidationError({'token': 'This verification link is invalid or expired.'}) from error
        with connection.cursor() as cursor:
            cursor.execute(
                """
                UPDATE user SET email_verified_at = COALESCE(email_verified_at, CURRENT_TIMESTAMP)
                WHERE user_id = %s AND LOWER(email) = %s
                """,
                [payload.get('user_id'), payload.get('email')],
            )
        account = query_one('SELECT email_verified_at FROM user WHERE user_id = %s', [payload.get('user_id')])
        if not account or account['email_verified_at'] is None:
            raise ValidationError({'token': 'This verification link is invalid or expired.'})
        return Response({'verified': True, 'verifiedAt': account['email_verified_at']})


class ProfileSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=80, required=False)
    last_name = serializers.CharField(max_length=80, required=False)


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(trim_whitespace=False)
    new_password = serializers.CharField(min_length=8, max_length=128, trim_whitespace=False)


def profile_payload(user_id):
    profile = query_one(
        """
        SELECT u.user_id AS id, u.first_name AS firstName, u.last_name AS lastName, u.email,
               r.role_name AS role, u.account_status AS status,
               u.email_verified_at AS emailVerifiedAt, u.created_at AS createdAt
        FROM user u JOIN role r ON r.role_id = u.role_id
        WHERE u.user_id = %s
        """,
        [user_id],
    )
    profile['organizations'] = query_all(
        """
        SELECT o.organization_id AS id, o.name, o.organization_type AS type,
               m.member_role AS memberRole, o.status
        FROM organization_member m JOIN organization o ON o.organization_id = m.organization_id
        WHERE m.user_id = %s AND m.is_active = TRUE
        ORDER BY o.name
        """,
        [user_id],
    )
    return profile


class ProfileView(APIView):
    """Profile Management: view and update your own account details and password."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({'profile': profile_payload(request.user.id)})

    def patch(self, request):
        serializer = ProfileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = {key: value.strip() for key, value in serializer.validated_data.items() if value.strip()}
        if not values:
            raise ValidationError('Enter a first or last name to update.')
        assignments = ', '.join(f'{key} = %s' for key in values)
        with connection.cursor() as cursor:
            cursor.execute(f'UPDATE user SET {assignments} WHERE user_id = %s', [*values.values(), request.user.id])
        return Response({'profile': profile_payload(request.user.id)})

    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        account = query_one('SELECT password_hash FROM user WHERE user_id = %s', [request.user.id])
        if not check_password(values['current_password'], account['password_hash']):
            raise ValidationError({'current_password': 'Your current password is incorrect.'})
        check_new_password(values['new_password'])
        with connection.cursor() as cursor:
            cursor.execute(
                'UPDATE user SET password_hash = %s WHERE user_id = %s',
                [make_password(values['new_password']), request.user.id],
            )
        notify(request.user.id, 'Security', 'Your password was changed.')
        return Response({'changed': True})


class NotificationsView(APIView):
    """Notifications: list your notifications and mark them as read."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        notifications = query_all(
            """
            SELECT notification_id AS id, notification_type AS type, message,
                   is_read AS isRead, created_at AS createdAt
            FROM notification WHERE user_id = %s
            ORDER BY created_at DESC, notification_id DESC
            LIMIT 50
            """,
            [request.user.id],
        )
        unread = query_one(
            'SELECT COUNT(*) AS count FROM notification WHERE user_id = %s AND is_read = FALSE',
            [request.user.id],
        )
        for item in notifications:
            item['isRead'] = bool(item['isRead'])
        return Response({'notifications': notifications, 'unread': unread['count']})

    def patch(self, request):
        ids = request.data.get('ids')
        with connection.cursor() as cursor:
            if ids == 'all':
                cursor.execute('UPDATE notification SET is_read = TRUE WHERE user_id = %s', [request.user.id])
            elif isinstance(ids, list) and ids and all(isinstance(value, int) for value in ids):
                placeholders = ', '.join(['%s'] * len(ids))
                cursor.execute(
                    f'UPDATE notification SET is_read = TRUE WHERE user_id = %s AND notification_id IN ({placeholders})',
                    [request.user.id, *ids],
                )
            else:
                raise ValidationError({'ids': 'Send a list of notification ids or "all".'})
            updated = cursor.rowcount
        return Response({'updated': updated})


class SystemSearchView(APIView):
    """Search System Information: one search box across items, events, organizations and categories."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        term = request.query_params.get('q', '').strip()
        if len(term) < 2:
            raise ValidationError({'q': 'Enter at least two characters to search.'})
        pattern = f'%{term}%'
        results = {
            'items': query_all(
                """
                SELECT item_id AS id, title, category, owner_name AS owner, pickup_location AS location
                FROM v_available_items
                WHERE title LIKE %s OR description LIKE %s OR category LIKE %s OR owner_name LIKE %s
                ORDER BY created_at DESC LIMIT 20
                """,
                [pattern] * 4,
            ),
            'events': query_all(
                """
                SELECT e.event_id AS id, e.title, e.event_type AS type, e.status, e.location,
                       o.name AS organization, e.start_at AS startAt
                FROM collection_event e JOIN organization o ON o.organization_id = e.organization_id
                WHERE e.status IN ('Planned', 'Active')
                  AND (e.title LIKE %s OR e.description LIKE %s OR e.location LIKE %s OR o.name LIKE %s)
                ORDER BY e.start_at LIMIT 20
                """,
                [pattern] * 4,
            ),
            'organizations': query_all(
                """
                SELECT organization_id AS id, name, organization_type AS type, location, contact_email AS contactEmail
                FROM organization
                WHERE status = 'Approved' AND (name LIKE %s OR location LIKE %s)
                ORDER BY name LIMIT 20
                """,
                [pattern] * 2,
            ),
            'categories': query_all(
                """
                SELECT category_id AS id, name, description, rules
                FROM category
                WHERE is_active = TRUE AND (name LIKE %s OR description LIKE %s)
                ORDER BY name LIMIT 20
                """,
                [pattern] * 2,
            ),
        }
        if request.user.role in {'Administrator', 'Community Moderator'}:
            results['users'] = query_all(
                """
                SELECT u.user_id AS id, CONCAT(u.first_name, ' ', u.last_name) AS name, u.email,
                       r.role_name AS role, u.account_status AS status
                FROM user u JOIN role r ON r.role_id = u.role_id
                WHERE CONCAT(u.first_name, ' ', u.last_name) LIKE %s OR u.email LIKE %s
                ORDER BY u.last_name LIMIT 20
                """,
                [pattern] * 2,
            )
        return Response({'query': term, 'results': results})


urlpatterns = [
    path('auth/register/', RegisterView.as_view(), name='register'),
    path('auth/verify-email/', VerifyEmailView.as_view(), name='verify-email'),
    path('profile/', ProfileView.as_view(), name='profile'),
    path('notifications/', NotificationsView.as_view(), name='notifications'),
    path('search/', SystemSearchView.as_view(), name='system-search'),
]
