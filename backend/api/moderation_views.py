"""Community Moderator use cases: moderation cases, warnings and temporary
restrictions, and escalation to an administrator."""
from django.db import connection, transaction
from django.urls import path
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from api.account_views import notify
from api.db import query_all, query_one
from api.permissions import IsAdministratorOrModerator, IsCommunityModerator
from api.restrictions import RESTRICTION_TYPES

CASE_SELECT = """
    SELECT mc.case_id AS id, mc.status, mc.findings, mc.resolution, mc.escalated_at AS escalatedAt,
           mc.closed_at AS closedAt, mc.report_id AS reportId, rp.reason, rp.details,
           rp.status AS reportStatus, rp.created_at AS reportedAt,
           CONCAT(reporter.first_name, ' ', reporter.last_name) AS reporter,
           CONCAT(assigned.first_name, ' ', assigned.last_name) AS assignedTo,
           CONCAT(escalated.first_name, ' ', escalated.last_name) AS escalatedTo,
           COALESCE(CONCAT('Listing: ', i.title), CONCAT('Event: ', ev.title), CONCAT('Exchange #', rp.exchange_id),
                    CONCAT('Organization: ', org.name), CONCAT('User: ', tu.first_name, ' ', tu.last_name)) AS target,
           rp.reported_user_id AS reportedUserId,
           CONCAT(tu.first_name, ' ', tu.last_name) AS reportedUser, tu.account_status AS reportedUserStatus,
           tr.role_name AS reportedUserRole, rp.item_id AS itemId, i.status AS itemStatus,
           (SELECT COUNT(*) FROM moderation_action ma WHERE ma.case_id = mc.case_id) AS actionCount
    FROM moderation_case mc
    JOIN report rp ON rp.report_id = mc.report_id
    JOIN user reporter ON reporter.user_id = rp.reporter_user_id
    LEFT JOIN user assigned ON assigned.user_id = mc.assigned_to_user_id
    LEFT JOIN user escalated ON escalated.user_id = mc.escalated_to_user_id
    LEFT JOIN user tu ON tu.user_id = rp.reported_user_id
    LEFT JOIN role tr ON tr.role_id = tu.role_id
    LEFT JOIN item i ON i.item_id = rp.item_id
    LEFT JOIN collection_event ev ON ev.event_id = rp.event_id
    LEFT JOIN organization org ON org.organization_id = rp.reported_organization_id
"""


def case_for_update(case_id):
    case = query_one(
        """
        SELECT mc.case_id, mc.status, mc.report_id, rp.reported_user_id, rp.item_id, rp.reporter_user_id
        FROM moderation_case mc JOIN report rp ON rp.report_id = mc.report_id
        WHERE mc.case_id = %s FOR UPDATE
        """,
        [case_id],
    )
    if not case:
        raise NotFound('Moderation case not found.')
    return case


class CaseOpenSerializer(serializers.Serializer):
    report_id = serializers.IntegerField(min_value=1)


class CaseUpdateSerializer(serializers.Serializer):
    findings = serializers.CharField(max_length=5000, required=False, allow_blank=True)
    outcome = serializers.ChoiceField(choices=['Resolved', 'Dismissed'], required=False)
    resolution = serializers.CharField(max_length=5000, required=False, allow_blank=True)
    assign_to_me = serializers.BooleanField(required=False)

    def validate(self, attrs):
        if attrs.get('outcome') and not attrs.get('resolution', '').strip():
            raise serializers.ValidationError({'resolution': 'Describe the final resolution before closing the case.'})
        return attrs


class ModerationCasesView(APIView):
    """Manage Moderation Cases (administrators see escalated cases here too)."""
    permission_classes = [IsAuthenticated, IsAdministratorOrModerator]

    def get(self, request):
        view = request.query_params.get('status', 'open')
        filters = {
            'open': "mc.status IN ('Open', 'In Progress', 'Escalated')",
            'escalated': "mc.status = 'Escalated'",
            'all': '1 = 1',
        }
        if view not in filters:
            raise ValidationError({'status': 'Choose open, escalated or all.'})
        cases = query_all(f"{CASE_SELECT} WHERE {filters[view]} ORDER BY FIELD(mc.status, 'Escalated', 'Open', 'In Progress', 'Closed'), mc.case_id DESC")
        actions = query_all(
            """
            SELECT ma.case_id AS caseId, ma.action_type AS actionType, ma.reason,
                   ma.restriction_ends_at AS restrictionEndsAt, ma.created_at AS createdAt,
                   CONCAT(u.first_name, ' ', u.last_name) AS performedBy
            FROM moderation_action ma JOIN user u ON u.user_id = ma.performed_by_user_id
            ORDER BY ma.created_at, ma.action_id
            """
        )
        for case in cases:
            case['actions'] = [action for action in actions if action['caseId'] == case['id']]
        return Response({'cases': cases})

    def post(self, request):
        if request.user.role != 'Community Moderator':
            raise PermissionDenied('Only community moderators open moderation cases.')
        serializer = CaseOpenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report_id = serializer.validated_data['report_id']
        with transaction.atomic(), connection.cursor() as cursor:
            report = query_one('SELECT status FROM report WHERE report_id = %s FOR UPDATE', [report_id])
            if not report:
                raise NotFound('Report not found.')
            if report['status'] in {'Resolved', 'Dismissed'}:
                raise ValidationError('This report is already closed.')
            if query_one('SELECT case_id FROM moderation_case WHERE report_id = %s', [report_id]):
                raise ValidationError('This report already has a moderation case.')
            cursor.execute(
                "INSERT INTO moderation_case (report_id, assigned_to_user_id, status) VALUES (%s, %s, 'In Progress')",
                [report_id, request.user.id],
            )
            case_id = cursor.lastrowid
            cursor.execute("UPDATE report SET status = 'Under Review' WHERE report_id = %s", [report_id])
        return Response({'id': case_id, 'status': 'In Progress'}, status=status.HTTP_201_CREATED)

    def patch(self, request, case_id):
        serializer = CaseUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        with transaction.atomic(), connection.cursor() as cursor:
            case = case_for_update(case_id)
            if case['status'] == 'Closed':
                raise ValidationError('This case is already closed.')
            if case['status'] == 'Escalated' and request.user.role != 'Administrator':
                raise PermissionDenied('An administrator is handling this escalated case.')
            if 'findings' in values:
                cursor.execute('UPDATE moderation_case SET findings = %s WHERE case_id = %s', [values['findings'].strip() or None, case_id])
            if values.get('assign_to_me'):
                cursor.execute("UPDATE moderation_case SET assigned_to_user_id = %s, status = IF(status = 'Open', 'In Progress', status) WHERE case_id = %s", [request.user.id, case_id])
            new_status = case['status']
            if values.get('outcome'):
                cursor.execute(
                    "UPDATE moderation_case SET status = 'Closed', resolution = %s, closed_at = CURRENT_TIMESTAMP WHERE case_id = %s",
                    [values['resolution'].strip(), case_id],
                )
                cursor.execute('UPDATE report SET status = %s WHERE report_id = %s', [values['outcome'], case['report_id']])
                notify(case['reporter_user_id'], 'Report Update', f"Your report #{case['report_id']} was {values['outcome'].lower()}: {values['resolution'].strip()}")
                new_status = 'Closed'
        return Response({'id': case_id, 'status': new_status})


class EscalateSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255)


class CaseEscalateView(APIView):
    """Escalate Serious Issues to an administrator."""
    permission_classes = [IsAuthenticated, IsCommunityModerator]

    def post(self, request, case_id):
        serializer = EscalateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data['reason'].strip()
        admin = query_one(
            """
            SELECT u.user_id FROM user u JOIN role r ON r.role_id = u.role_id
            WHERE r.role_name = 'Administrator' AND u.account_status = 'Active'
            ORDER BY u.user_id LIMIT 1
            """
        )
        if not admin:
            raise ValidationError('No active administrator is available to receive the escalation.')
        with transaction.atomic(), connection.cursor() as cursor:
            case = case_for_update(case_id)
            if case['status'] in {'Closed', 'Escalated'}:
                raise ValidationError(f"This case is already {case['status'].lower()}.")
            cursor.execute(
                """
                UPDATE moderation_case SET status = 'Escalated', escalated_to_user_id = %s,
                       escalated_at = CURRENT_TIMESTAMP WHERE case_id = %s
                """,
                [admin['user_id'], case_id],
            )
            cursor.execute(
                "INSERT INTO moderation_action (case_id, performed_by_user_id, action_type, reason) VALUES (%s, %s, 'Account Referred', %s)",
                [case_id, request.user.id, reason],
            )
            notify(admin['user_id'], 'Escalated Case', f'Moderation case #{case_id} was escalated to you: {reason}')
        return Response({'id': case_id, 'status': 'Escalated'})


class ModerationActionSerializer(serializers.Serializer):
    action_type = serializers.ChoiceField(choices=['Warning', *RESTRICTION_TYPES, 'Listing Removed'])
    reason = serializers.CharField(max_length=255)
    days = serializers.IntegerField(min_value=1, max_value=90, required=False)

    def validate(self, attrs):
        if attrs['action_type'] in RESTRICTION_TYPES and not attrs.get('days'):
            raise serializers.ValidationError({'days': 'Choose how many days the restriction lasts.'})
        return attrs


class CaseActionView(APIView):
    """Warn or Temporarily Restrict Users (and remove a reported listing)."""
    permission_classes = [IsAuthenticated, IsAdministratorOrModerator]

    def post(self, request, case_id):
        serializer = ModerationActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        action_type, reason = values['action_type'], values['reason'].strip()
        with transaction.atomic(), connection.cursor() as cursor:
            case = case_for_update(case_id)
            if case['status'] == 'Closed':
                raise ValidationError('Actions cannot be added to a closed case.')
            if case['status'] == 'Escalated' and request.user.role != 'Administrator':
                raise PermissionDenied('An administrator is handling this escalated case.')
            notes, ends_at = None, None
            if action_type == 'Listing Removed':
                if not case['item_id']:
                    raise ValidationError('This report is not about a listing.')
                cursor.execute("UPDATE item SET status = 'Removed' WHERE item_id = %s AND status IN ('Available', 'Pending Review')", [case['item_id']])
                notes = f"Item {case['item_id']} set to Removed."
            else:
                target = query_one(
                    'SELECT u.user_id, r.role_name FROM user u JOIN role r ON r.role_id = u.role_id WHERE u.user_id = %s',
                    [case['reported_user_id']],
                )
                if not target:
                    raise ValidationError('This report does not name a member to warn or restrict.')
                if target['role_name'] in {'Administrator', 'Community Moderator'}:
                    raise ValidationError('Staff accounts are reviewed by an administrator, not restricted here.')
                if action_type in RESTRICTION_TYPES:
                    ends_at = query_one('SELECT NOW() + INTERVAL %s DAY AS ends', [values['days']])['ends']
                    notes = f"{action_type} for {values['days']} days."
                    notify(target['user_id'], 'Account Restricted',
                           f"A community moderator applied a {values['days']}-day {action_type.lower()}: {reason}")
                else:
                    notify(target['user_id'], 'Warning', f'A community moderator issued a warning: {reason}')
            cursor.execute(
                """
                INSERT INTO moderation_action (case_id, performed_by_user_id, action_type, reason, restriction_ends_at, notes)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                [case_id, request.user.id, action_type, reason, ends_at, notes],
            )
            action_id = cursor.lastrowid
            cursor.execute("UPDATE moderation_case SET status = IF(status = 'Open', 'In Progress', status) WHERE case_id = %s", [case_id])
        return Response({'id': action_id, 'actionType': action_type, 'restrictionEndsAt': ends_at}, status=status.HTTP_201_CREATED)


urlpatterns = [
    path('moderation/cases/', ModerationCasesView.as_view(), name='moderation-cases'),
    path('moderation/cases/<int:case_id>/', ModerationCasesView.as_view(), name='moderation-case'),
    path('moderation/cases/<int:case_id>/escalate/', CaseEscalateView.as_view(), name='moderation-case-escalate'),
    path('moderation/cases/<int:case_id>/actions/', CaseActionView.as_view(), name='moderation-case-actions'),
]
