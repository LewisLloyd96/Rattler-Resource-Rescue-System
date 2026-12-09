"""Part 1 - All roles: Account Registration, Sign-in/Sign-out, Profile Management,
Notifications, Search System Information."""
from final_common import RUN, call, check, login, sql

TITLE = 'Part 1: all roles'


def run():
    email = f'final.tester{RUN}@famu.edu'
    status, body = call('auth/register/', 'POST', {
        'first_name': 'Final', 'last_name': 'Tester', 'email': email, 'password': 'Rattler2026x'})
    check('UC Account Registration: campus email registers a Campus User', status == 201, status)
    row = sql('SELECT r.role_name, u.email_verified_at FROM user u JOIN role r USING (role_id) WHERE email = %s', [email])
    check('  stored in MySQL as an unverified Campus User', row and row[0]['role_name'] == 'Campus User' and row[0]['email_verified_at'] is None)
    status, _ = call('auth/register/', 'POST', {'first_name': 'A', 'last_name': 'B', 'email': 'someone@gmail.com', 'password': 'Rattler2026x'})
    check('  non-campus email is rejected', status == 400, status)
    status, _ = call('auth/register/', 'POST', {'first_name': 'A', 'last_name': 'B', 'email': email, 'password': 'Rattler2026x'})
    check('  duplicate email is rejected', status == 400, status)
    status, _ = call('auth/verify-email/', 'POST', {'token': body.get('verificationToken')})
    verified = sql('SELECT email_verified_at FROM user WHERE email = %s', [email])[0]['email_verified_at']
    check('  verification link sets email_verified_at', status == 200 and verified is not None)

    status, _ = call('auth/login/', 'POST', {'email': email, 'password': 'wrong-password1'})
    check('UC Sign-in: wrong password is refused', status == 401, status)
    token = login(email, 'Rattler2026x')
    status, me = call('auth/me/', token=token)
    check('  new account signs in and loads its role', status == 200 and me['role'] == 'Campus User')

    status, _ = call('profile/', 'PATCH', {'first_name': 'Finley'}, token)
    name = sql('SELECT first_name FROM user WHERE email = %s', [email])[0]['first_name']
    check('UC Profile Management: name change saved in MySQL', status == 200 and name == 'Finley')
    status, _ = call('profile/', 'POST', {'current_password': 'nope', 'new_password': 'Rattler2026y'}, token)
    check('  wrong current password is rejected', status == 400, status)
    status, _ = call('profile/', 'POST', {'current_password': 'Rattler2026x', 'new_password': 'Rattler2026y'}, token)
    check('  password change succeeds and the new password works', status == 200 and login(email, 'Rattler2026y'))

    status, body = call('notifications/', token=token)
    check('UC Notifications: welcome and security notifications listed', status == 200 and body['unread'] >= 2, body.get('unread'))
    call('notifications/', 'PATCH', {'ids': 'all'}, token)
    unread = sql('SELECT COUNT(*) AS n FROM notification n JOIN user u USING (user_id) WHERE u.email = %s AND n.is_read = FALSE', [email])[0]['n']
    check('  mark all as read updates MySQL', unread == 0)

    status, body = call('search/?q=library', token=token)
    check('UC Search System Information: finds organizations and items', status == 200 and body['results']['organizations'], status)
    check('  campus users do not see account search', 'users' not in body.get('results', {}))
    status, body = call('search/?q=tyrell', token=login('admin'))
    check('  administrators can search accounts', status == 200 and body['results'].get('users'))
    status, _ = call('search/?q=a', token=token)
    check('  one-character search is rejected', status == 400, status)
