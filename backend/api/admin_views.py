"""Administrator use cases: manage departments and student organizations, manage
roles and permissions, and monitor system activity."""
from django.db import IntegrityError, connection, transaction
from django.urls import path
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from api.account_views import notify
from api.db import query_all, query_one
from api.permissions import IsAdministrator

REPRESENTATIVE_ROLE = {'Department': 'Department Representative', 'Student Organization': 'Student Organization Representative'}


class OrganizationSerializer(serializers.Serializer):
    organization_type = serializers.ChoiceField(choices=['Department', 'Student Organization'])
    name = serializers.CharField(max_length=150)
    location = serializers.CharField(max_length=150, required=False, allow_blank=True)
    contact_email = serializers.EmailField(required=False, allow_blank=True)


class OrganizationUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150, required=False)
    location = serializers.CharField(max_length=150, required=False, allow_blank=True)
    contact_email = serializers.EmailField(required=False, allow_blank=True)
    status = serializers.ChoiceField(choices=['Pending', 'Approved', 'Inactive'], required=False)


class OrganizationsAdminView(APIView):
    """Manage Departments and Student Organizations."""
    permission_classes = [IsAuthenticated, IsAdministrator]

    def get(self, request):
        organizations = query_all(
            """
            SELECT o.organization_id AS id, o.organization_type AS type, o.name, o.location,
                   o.contact_email AS contactEmail, o.status,
                   (SELECT COUNT(*) FROM item i WHERE i.owner_organization_id = o.organization_id) AS listings
            FROM organization o ORDER BY o.organization_type, o.name
            """
        )
        members = query_all(
            """
            SELECT m.organization_id AS organizationId, u.user_id AS userId,
                   CONCAT(u.first_name, ' ', u.last_name) AS name, u.email, m.member_role AS memberRole, m.is_active AS isActive
            FROM organization_member m JOIN user u ON u.user_id = m.user_id
            ORDER BY u.last_name
            """
        )
        for organization in organizations:
            organization['members'] = [
                {**member, 'isActive': bool(member['isActive'])}
                for member in members if member['organizationId'] == organization['id']
            ]
        return Response({'organizations': organizations})

    def post(self, request):
        serializer = OrganizationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO organization (organization_type, name, location, contact_email, status)
                    VALUES (%s, %s, %s, %s, 'Approved')
                    """,
                    [values['organization_type'], values['name'].strip(), values.get('location') or None,
                     values.get('contact_email') or None],
                )
                organization_id = cursor.lastrowid
        except IntegrityError as error:
            raise ValidationError({'name': 'An organization with that name already exists.'}) from error
        return Response({'id': organization_id, 'status': 'Approved'}, status=status.HTTP_201_CREATED)

    def patch(self, request, organization_id):
        serializer = OrganizationUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = {key: (value or None) if key != 'status' else value for key, value in serializer.validated_data.items()}
        if not values:
            raise ValidationError('Provide a field to update.')
        if not query_one('SELECT organization_id FROM organization WHERE organization_id = %s', [organization_id]):
            raise NotFound('Organization not found.')
        assignments = ', '.join(f'{key} = %s' for key in values)
        try:
            with connection.cursor() as cursor:
                cursor.execute(f'UPDATE organization SET {assignments} WHERE organization_id = %s', [*values.values(), organization_id])
        except IntegrityError as error:
            raise ValidationError({'name': 'An organization with that name already exists.'}) from error
        return Response({'id': organization_id, **values})


class MemberSerializer(serializers.Serializer):
    email = serializers.EmailField()
    member_role = serializers.ChoiceField(choices=['Representative', 'Primary Contact'], default='Representative')


class OrganizationMembersView(APIView):
    """Add or remove the representatives who act for an organization."""
    permission_classes = [IsAuthenticated, IsAdministrator]

    def post(self, request, organization_id):
        serializer = MemberSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        organization = query_one('SELECT name, organization_type FROM organization WHERE organization_id = %s', [organization_id])
        if not organization:
            raise NotFound('Organization not found.')
        user = query_one(
            'SELECT u.user_id, r.role_name FROM user u JOIN role r ON r.role_id = u.role_id WHERE LOWER(u.email) = %s',
            [values['email'].strip().lower()],
        )
        if not user:
            raise ValidationError({'email': 'No account uses that email.'})
        needed = REPRESENTATIVE_ROLE[organization['organization_type']]
        if user['role_name'] != needed:
            raise ValidationError({'email': f'Give this account the {needed} role before adding it.'})
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO organization_member (organization_id, user_id, member_role, approved_at, is_active)
                VALUES (%s, %s, %s, CURRENT_TIMESTAMP, TRUE)
                ON DUPLICATE KEY UPDATE member_role = VALUES(member_role), is_active = TRUE,
                                        approved_at = COALESCE(approved_at, CURRENT_TIMESTAMP)
                """,
                [organization_id, user['user_id'], values['member_role']],
            )
        notify(user['user_id'], 'Organization Access', f"You can now act for {organization['name']}.")
        return Response({'organizationId': organization_id, 'userId': user['user_id']}, status=status.HTTP_201_CREATED)

    def patch(self, request, organization_id, user_id):
        is_active = request.data.get('is_active')
        if not isinstance(is_active, bool):
            raise ValidationError({'is_active': 'Send true or false.'})
        with connection.cursor() as cursor:
            cursor.execute(
                'UPDATE organization_member SET is_active = %s WHERE organization_id = %s AND user_id = %s',
                [is_active, organization_id, user_id],
            )
            if cursor.rowcount == 0 and not query_one(
                'SELECT 1 AS found FROM organization_member WHERE organization_id = %s AND user_id = %s', [organization_id, user_id]
            ):
                raise NotFound('Representative not found.')
        return Response({'organizationId': organization_id, 'userId': user_id, 'isActive': is_active})


class RolesView(APIView):
    """Manage Roles and Permissions: the role/permission matrix."""
    permission_classes = [IsAuthenticated, IsAdministrator]

    def get(self, request):
        roles = query_all(
            """
            SELECT r.role_id AS id, r.role_name AS name,
                   (SELECT COUNT(*) FROM user u WHERE u.role_id = r.role_id) AS users
            FROM role r ORDER BY r.role_id
            """
        )
        permissions = query_all('SELECT permission_id AS id, permission_code AS code, description FROM permission ORDER BY permission_id')
        grants = query_all('SELECT role_id AS roleId, permission_id AS permissionId FROM role_permission')
        for role in roles:
            role['permissionIds'] = [grant['permissionId'] for grant in grants if grant['roleId'] == role['id']]
        return Response({'roles': roles, 'permissions': permissions})

    def patch(self, request, role_id):
        permission_id, granted = request.data.get('permission_id'), request.data.get('granted')
        if not isinstance(permission_id, int) or not isinstance(granted, bool):
            raise ValidationError('Send permission_id and granted (true or false).')
        role = query_one('SELECT role_name FROM role WHERE role_id = %s', [role_id])
        if not role or not query_one('SELECT permission_id FROM permission WHERE permission_id = %s', [permission_id]):
            raise NotFound('Role or permission not found.')
        if role['role_name'] == 'Administrator' and not granted:
            raise ValidationError('Administrators keep every permission so the system can always be managed.')
        with connection.cursor() as cursor:
            if granted:
                cursor.execute('INSERT IGNORE INTO role_permission (role_id, permission_id) VALUES (%s, %s)', [role_id, permission_id])
            else:
                cursor.execute('DELETE FROM role_permission WHERE role_id = %s AND permission_id = %s', [role_id, permission_id])
        return Response({'roleId': role_id, 'permissionId': permission_id, 'granted': granted})


class UserRoleSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=['Campus User', 'Department Representative', 'Student Organization Representative',
                                            'Community Moderator', 'Administrator'])
    justification = serializers.CharField(max_length=2000)


class UserRoleView(APIView):
    """Assign a user's role; every change is written to the audit log."""
    permission_classes = [IsAuthenticated, IsAdministrator]

    def patch(self, request, user_id):
        serializer = UserRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        if user_id == request.user.id:
            raise ValidationError('You cannot change your own role.')
        with transaction.atomic(), connection.cursor() as cursor:
            current = query_one(
                'SELECT r.role_name FROM user u JOIN role r ON r.role_id = u.role_id WHERE u.user_id = %s FOR UPDATE OF u', [user_id]
            )
            if not current:
                raise NotFound('Account not found.')
            if current['role_name'] == values['role']:
                raise ValidationError(f"This account is already a {values['role']}.")
            cursor.execute('UPDATE user SET role_id = (SELECT role_id FROM role WHERE role_name = %s) WHERE user_id = %s', [values['role'], user_id])
            cursor.execute(
                'INSERT INTO audit_log (actor_user_id, target_user_id, action, justification) VALUES (%s, %s, %s, %s)',
                [request.user.id, user_id, f"role: {current['role_name']} -> {values['role']}"[:60], values['justification'].strip()],
            )
            if current['role_name'] in REPRESENTATIVE_ROLE.values():
                cursor.execute('UPDATE organization_member SET is_active = FALSE WHERE user_id = %s', [user_id])
            notify(user_id, 'Role Changed', f"An administrator changed your role to {values['role']}.")
        return Response({'id': user_id, 'role': values['role']})


class SystemActivityView(APIView):
    """Monitor System Activity: a live feed of what is happening across the system."""
    permission_classes = [IsAuthenticated, IsAdministrator]

    def get(self, request):
        counts = query_one(
            """
            SELECT
              (SELECT COUNT(*) FROM user WHERE created_at >= NOW() - INTERVAL 7 DAY) AS newAccounts,
              (SELECT COUNT(*) FROM item WHERE created_at >= NOW() - INTERVAL 7 DAY) AS newListings,
              (SELECT COUNT(*) FROM reservation WHERE reserved_at >= NOW() - INTERVAL 7 DAY) AS newReservations,
              (SELECT COUNT(*) FROM exchange WHERE completed_at >= NOW() - INTERVAL 7 DAY) AS completedExchanges,
              (SELECT COUNT(*) FROM report WHERE created_at >= NOW() - INTERVAL 7 DAY) AS newReports,
              (SELECT COUNT(*) FROM moderation_case WHERE status = 'Escalated') AS escalatedCases
            """
        )
        feed = query_all(
            """
            SELECT * FROM (
              SELECT created_at AS at, 'Account' AS kind,
                     CONCAT(first_name, ' ', last_name, ' registered (', email, ')') AS summary FROM user
              UNION ALL
              SELECT i.created_at, 'Listing', CONCAT(u.first_name, ' ', u.last_name, ' listed "', i.title, '" (', i.status, ')')
                FROM item i JOIN user u ON u.user_id = i.posted_by_user_id
              UNION ALL
              SELECT r.reserved_at, 'Reservation', CONCAT(u.first_name, ' ', u.last_name, ' reserved "', i.title, '" (', r.status, ')')
                FROM reservation r JOIN user u ON u.user_id = r.reserved_by_user_id JOIN item i ON i.item_id = r.item_id
              UNION ALL
              SELECT x.completed_at, 'Exchange', CONCAT('Exchange #', x.exchange_id, ' completed for "', i.title, '"')
                FROM exchange x JOIN reservation r ON r.reservation_id = x.reservation_id JOIN item i ON i.item_id = r.item_id
               WHERE x.completed_at IS NOT NULL
              UNION ALL
              SELECT rp.created_at, 'Report', CONCAT(u.first_name, ' ', u.last_name, ' reported: ', rp.reason, ' (', rp.status, ')')
                FROM report rp JOIN user u ON u.user_id = rp.reporter_user_id
              UNION ALL
              SELECT ma.created_at, 'Moderation', CONCAT(u.first_name, ' ', u.last_name, ': ', ma.action_type, ' - ', ma.reason)
                FROM moderation_action ma JOIN user u ON u.user_id = ma.performed_by_user_id
              UNION ALL
              SELECT a.created_at, 'Admin change', CONCAT(u.first_name, ' ', u.last_name, ' changed ', t.first_name, ' ', t.last_name, ' ', a.action)
                FROM audit_log a JOIN user u ON u.user_id = a.actor_user_id LEFT JOIN user t ON t.user_id = a.target_user_id
            ) activity
            ORDER BY at DESC
            LIMIT 60
            """
        )
        audit = query_all(
            """
            SELECT a.log_id AS id, a.action, a.justification, a.created_at AS createdAt,
                   CONCAT(u.first_name, ' ', u.last_name) AS actor, CONCAT(t.first_name, ' ', t.last_name) AS target
            FROM audit_log a JOIN user u ON u.user_id = a.actor_user_id LEFT JOIN user t ON t.user_id = a.target_user_id
            ORDER BY a.created_at DESC, a.log_id DESC LIMIT 30
            """
        )
        return Response({'counts': counts, 'feed': feed, 'audit': audit})


urlpatterns = [
    path('admin/organizations/', OrganizationsAdminView.as_view(), name='admin-organizations'),
    path('admin/organizations/<int:organization_id>/', OrganizationsAdminView.as_view(), name='admin-organization'),
    path('admin/organizations/<int:organization_id>/members/', OrganizationMembersView.as_view(), name='admin-organization-members'),
    path('admin/organizations/<int:organization_id>/members/<int:user_id>/', OrganizationMembersView.as_view(), name='admin-organization-member'),
    path('admin/roles/', RolesView.as_view(), name='admin-roles'),
    path('admin/roles/<int:role_id>/', RolesView.as_view(), name='admin-role'),
    path('users/<int:user_id>/role/', UserRoleView.as_view(), name='user-role'),
    path('admin/activity-feed/', SystemActivityView.as_view(), name='admin-activity-feed'),
]
