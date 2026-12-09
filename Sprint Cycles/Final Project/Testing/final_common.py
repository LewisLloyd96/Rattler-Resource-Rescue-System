"""Shared helpers for the final-project acceptance tests.

The tests call the running API (http://127.0.0.1:8000) and check MySQL
directly with SELECT statements read from backend/.env. They write real data,
so reload the database before the demo:
  01_schema.sql, 02_sample_data.sql, 05_demo_passwords.sql, then the grants
  in 06_app_read_grants.sql and 07_final_project_grants.sql.
"""
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

import pymysql
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[3]
BASE = 'http://127.0.0.1:8000/api/'
PASSWORD = 'Rattler2026!'  # development password set by 05_demo_passwords.sql
RUN = time.strftime('%H%M%S')  # makes this run's data unique

ACCOUNTS = {
    'admin': 'angela.brooks@famu.edu',
    'campus': 'jordan2.davis@famu.edu',
    'campus2': 'imani.scott@famu.edu',
    'campus3': 'elijah.moore@famu.edu',
    'dept': 'robert.hayes@famu.edu',
    'org': 'jasmine1.carter@famu.edu',
    'mod': 'marcus.johnson@famu.edu',
}

results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}{f'  ({detail})' if detail else ''}")


def call(path, method='GET', body=None, token=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = f'Bearer {token}'
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.status, json.loads(response.read() or b'{}')
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b'{}')


def sql(query, args=()):
    env = dotenv_values(ROOT / 'backend' / '.env')
    connection = pymysql.connect(
        host=env.get('DB_HOST', '127.0.0.1'), port=int(env.get('DB_PORT', 3306)),
        user=env.get('DB_USER', 'root'), password=env.get('DB_PASSWORD', ''),
        database=env.get('DB_NAME', 'rattler_resource_rescue'),
        cursorclass=pymysql.cursors.DictCursor, autocommit=True,
    )
    with connection, connection.cursor() as cursor:
        cursor.execute(query, args)
        return cursor.fetchall()


_tokens = {}


def login(who, password=PASSWORD):
    email = ACCOUNTS.get(who, who)
    if (email, password) not in _tokens:
        status, body = call('auth/login/', 'POST', {'email': email, 'password': password})
        assert status == 200, f'login failed for {email}: {body}'
        _tokens[(email, password)] = body['token']
    return _tokens[(email, password)]
