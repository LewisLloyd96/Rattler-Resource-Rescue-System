"""Part 4 - Community Moderator and Administrator: Review Reported Users, Manage
Moderation Cases, Warn or Temporarily Restrict Users, Review Collection Drive Reports,
Escalate Serious Issues, Manage Departments and Student Organizations, Manage Roles and
Permissions, Monitor System Activity, Generate System-Usage and Reuse Reports."""
from final_common import ACCOUNTS, RUN, call, check, login, sql

TITLE = 'Part 4: moderators and administrators'


def run():
    mod, admin, campus = login('mod'), login('admin'), login('campus2')
    email = f'restricted.member{RUN}@famu.edu'
    status, registered = call('auth/register/', 'POST', {'first_name': 'Riley', 'last_name': 'Member', 'email': email, 'password': 'Rattler2026x'})
    call('auth/verify-email/', 'POST', {'token': registered['verificationToken']})
    member_id = sql('SELECT user_id FROM user WHERE email = %s', [email])[0]['user_id']
    status, report = call('reports/submit/', 'POST', {'target_type': 'user', 'email': email, 'reason': 'Harassment', 'details': f'Rude messages {RUN}'}, campus)

    status, body = call('reports/?type=Account&status=all', token=mod)
    row = next((r for r in body.get('reports', []) if r['id'] == report.get('id')), None)
    check('UC Review Reported Users: report shows the member, status and report count',
          status == 200 and row and row['reportedUserStatus'] == 'Active' and row['reportedUserReportCount'] >= 1, status)
    status, body = call('reports/?type=Collection%20drive&status=all', token=mod)
    check('UC Review Collection Drive Reports: only event reports are listed',
          status == 200 and body['reports'] and all(r['eventId'] for r in body['reports']), status)

    status, case = call('moderation/cases/', 'POST', {'report_id': report['id']}, mod)
    row = sql('SELECT mc.status, rp.status AS report FROM moderation_case mc JOIN report rp USING (report_id) WHERE mc.case_id = %s', [case.get('id', 0)])
    check('UC Manage Moderation Cases: case opened and report moved to Under Review',
          status == 201 and row and row[0] == {'status': 'In Progress', 'report': 'Under Review'}, status)
    status, _ = call('moderation/cases/', 'POST', {'report_id': report['id']}, mod)
    check('  a second case for the same report is rejected', status == 400, status)
    call(f"moderation/cases/{case['id']}/", 'PATCH', {'findings': 'Screenshots confirm two rude messages.'}, mod)
    check('  findings saved', sql('SELECT findings FROM moderation_case WHERE case_id = %s', [case['id']])[0]['findings'].startswith('Screenshots'))
    status, _ = call('moderation/cases/', token=campus)
    check('  campus users cannot see moderation cases', status == 403, status)

    status, _ = call(f"moderation/cases/{case['id']}/actions/", 'POST', {'action_type': 'Warning', 'reason': 'Keep messages respectful.'}, mod)
    warned = sql("SELECT COUNT(*) AS n FROM notification WHERE user_id = %s AND notification_type = 'Warning'", [member_id])[0]['n']
    check('UC Warn or Temporarily Restrict Users: warning recorded and the member notified', status == 201 and warned == 1, status)
    status, _ = call(f"moderation/cases/{case['id']}/actions/", 'POST', {'action_type': 'Reservation Restriction', 'reason': 'Second incident.'}, mod)
    check('  a restriction without a length is rejected', status == 400, status)
    status, _ = call(f"moderation/cases/{case['id']}/actions/", 'POST', {'action_type': 'Messaging Restriction', 'reason': 'Second incident.', 'days': 7}, mod)
    ends = sql("SELECT restriction_ends_at FROM moderation_action WHERE case_id = %s AND action_type = 'Messaging Restriction'", [case['id']])
    check('  7-day messaging restriction stored with its end date', status == 201 and ends and ends[0]['restriction_ends_at'], status)
    member = login(email, 'Rattler2026x')
    status, body = call('messages/', 'POST', {'recipient_email': ACCOUNTS['campus2'], 'body': 'hello'}, member)
    check('  the restricted member cannot send messages', status == 403, body.get('detail'))
    status, _ = call('profile/', token=member)
    check('  the rest of the account still works', status == 200, status)

    status, _ = call(f"moderation/cases/{case['id']}/escalate/", 'POST', {'reason': 'Pattern of harassment; needs conduct referral.'}, mod)
    row = sql('SELECT status, escalated_to_user_id FROM moderation_case WHERE case_id = %s', [case['id']])[0]
    check('UC Escalate Serious Issues: case escalated to an administrator', status == 200 and row['status'] == 'Escalated' and row['escalated_to_user_id'] == 1, row['status'])
    status, _ = call(f"moderation/cases/{case['id']}/", 'PATCH', {'findings': 'more'}, mod)
    check('  moderators can no longer change an escalated case', status == 403, status)
    status, body = call('moderation/cases/?status=escalated', token=admin)
    check('  the administrator sees the escalated case', any(c['id'] == case['id'] for c in body.get('cases', [])))
    status, _ = call(f"moderation/cases/{case['id']}/", 'PATCH', {'outcome': 'Resolved', 'resolution': 'Referred to student conduct; restriction stands.'}, admin)
    row = sql('SELECT mc.status, rp.status AS report FROM moderation_case mc JOIN report rp USING (report_id) WHERE mc.case_id = %s', [case['id']])[0]
    check('UC Review Reported Activity: administrator closes the case and resolves the report', status == 200 and row == {'status': 'Closed', 'report': 'Resolved'}, row)

    name = f'Final Demo Society {RUN}'
    status, org = call('admin/organizations/', 'POST', {'organization_type': 'Student Organization', 'name': name, 'location': 'Student Union'}, admin)
    check('UC Manage Departments and Student Organizations: organization created', status == 201 and sql('SELECT status FROM organization WHERE name = %s', [name])[0]['status'] == 'Approved', status)
    status, _ = call('admin/organizations/', 'POST', {'organization_type': 'Student Organization', 'name': name}, admin)
    check('  duplicate names are rejected', status == 400, status)
    status, _ = call(f"admin/organizations/{org['id']}/members/", 'POST', {'email': 'darnell.thomas@famu.edu'}, admin)
    check('  a student organization representative is added', status == 201 and sql('SELECT COUNT(*) AS n FROM organization_member WHERE organization_id = %s', [org['id']])[0]['n'] == 1, status)
    status, _ = call(f"admin/organizations/{org['id']}/members/", 'POST', {'email': 'jordan2.davis@famu.edu'}, admin)
    check('  a campus user cannot represent an organization', status == 400, status)
    status, _ = call(f"admin/organizations/{org['id']}/", 'PATCH', {'status': 'Inactive'}, admin)
    check('  the organization is deactivated', status == 200 and sql('SELECT status FROM organization WHERE organization_id = %s', [org['id']])[0]['status'] == 'Inactive')

    status, body = call('admin/roles/', token=admin)
    check('UC Manage Roles and Permissions: role and permission matrix loads', status == 200 and len(body['roles']) == 5 and len(body['permissions']) >= 14, status)
    campus_role = next(role['id'] for role in body['roles'] if role['name'] == 'Campus User')
    call(f'admin/roles/{campus_role}/', 'PATCH', {'permission_id': 14, 'granted': True}, admin)
    granted = sql('SELECT COUNT(*) AS n FROM role_permission WHERE role_id = %s AND permission_id = 14', [campus_role])[0]['n']
    call(f'admin/roles/{campus_role}/', 'PATCH', {'permission_id': 14, 'granted': False}, admin)
    revoked = sql('SELECT COUNT(*) AS n FROM role_permission WHERE role_id = %s AND permission_id = 14', [campus_role])[0]['n']
    check('  a permission is granted and revoked in MySQL', granted == 1 and revoked == 0)
    admin_role = next(role['id'] for role in body['roles'] if role['name'] == 'Administrator')
    status, _ = call(f'admin/roles/{admin_role}/', 'PATCH', {'permission_id': 11, 'granted': False}, admin)
    check('  administrator permissions cannot be removed', status == 400, status)
    status, _ = call(f'users/{member_id}/role/', 'PATCH', {'role': 'Student Organization Representative', 'justification': 'Elected club officer.'}, admin)
    role = sql('SELECT r.role_name FROM user u JOIN role r USING (role_id) WHERE user_id = %s', [member_id])[0]['role_name']
    logged = sql("SELECT COUNT(*) AS n FROM audit_log WHERE target_user_id = %s AND action LIKE 'role:%%'", [member_id])[0]['n']
    check('  role change saved and written to the audit log', status == 200 and role == 'Student Organization Representative' and logged == 1, status)
    status, _ = call('users/1/role/', 'PATCH', {'role': 'Campus User', 'justification': 'x'}, admin)
    check('  administrators cannot change their own role', status == 400, status)
    status, _ = call('admin/roles/', token=mod)
    check('  moderators cannot manage roles', status == 403, status)

    status, body = call('admin/activity-feed/', token=admin)
    check('UC Monitor System Activity: feed and audit log returned', status == 200 and body['feed'] and body['audit'] and 'newListings' in body['counts'], status)
    status, body = call('activity-reports/', token=admin)
    check('UC Generate System-Usage and Reuse Reports: reuse totals included',
          status == 200 and body['metrics']['itemsReused'] >= 1 and 'estimatedValueReused' in body['metrics'], body.get('metrics'))
