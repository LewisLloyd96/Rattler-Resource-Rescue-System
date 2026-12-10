"""Temporary restrictions issued by community moderators (Warn or Temporarily Restrict Users)."""
from rest_framework.exceptions import PermissionDenied

from api.db import query_one

RESTRICTION_TYPES = ['Reservation Restriction', 'Listing Restriction', 'Messaging Restriction']


def active_restriction(user_id, restriction_type):
    """Return the end time of an unexpired restriction of this type, if there is one."""
    row = query_one(
        """
        SELECT MAX(ma.restriction_ends_at) AS ends_at
        FROM moderation_action ma
        JOIN moderation_case mc ON mc.case_id = ma.case_id
        JOIN report rp ON rp.report_id = mc.report_id
        WHERE rp.reported_user_id = %s AND ma.action_type = %s AND ma.restriction_ends_at > NOW()
        """,
        [user_id, restriction_type],
    )
    return row['ends_at'] if row else None


def check_restriction(user_id, restriction_type):
    ends_at = active_restriction(user_id, restriction_type)
    if ends_at:
        activity = restriction_type.replace(' Restriction', '').lower()
        raise PermissionDenied(f'A moderator restricted your {activity} privileges until {ends_at.replace("T", " ")[:16]}.')
