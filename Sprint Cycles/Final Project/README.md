# Final Project: Use Cases Fulfilled

**Final Demonstration Day:** Thursday, December 10, 5:30 – 7:30 p.m.

**Requirement:** demonstrate at least 80% of the use cases in the System Requirements document (36 of 45).

**Fulfilled:** **45 of 45 use cases (100%).** Every use case below works end to end: React screen → Django API → MySQL. Each one is covered by an automated acceptance test that checks the API and then reads MySQL directly.

| Team member | Part | Use cases added for the final project |
|---|---|---|
| Lloyd Lewis | Part 1: all roles | Account Registration, Profile Management, Notifications, Search System Information |
| Isaiah Miller | Part 2: Campus User and Department | Arrange and Complete Exchange, Participate in Collection Drives, Report Item or Exchange Problem, View Personal Reuse History, Search and Receive Items for Department, Arrange Department Exchange, View Department Reuse History, Report Problem |
| Naser Halloum | Part 3: Student Organization | List Organization Items, Reserve or Receive Items for Organization, Manage Drive Donations, Manage Giveaway Distribution, Manage Organization Exchanges, Generate Organization Activity Report |
| Ondrea Wagner | Part 4: Moderator and Administrator | Review Reported Users, Manage Moderation Cases, Warn or Temporarily Restrict Users, Review Collection Drive Reports, Escalate Serious Issues, Manage Departments and Student Organizations, Manage Roles and Permissions, Monitor System Activity, Generate System-Usage and Reuse Reports |

Use cases not listed in that table were built in Sprints I–V.

The slides for the demonstration are in [`Final_Presentation.pdf`](Final_Presentation.pdf).

## Use case list

All sample accounts use the password `Rattler2026!`.

### All Roles (5 of 5)

| # | Use case | Where to demonstrate it |
|---|---|---|
| 1 | Account Registration | Sign-in page → **Create an account** → **Open verification link** → sign in |
| 2 | Sign-in / Sign-out | Sign-in page; **Sign out** at the bottom of the sidebar |
| 3 | Profile Management | Any role → **My profile** (edit name, change password) |
| 4 | Notifications | Bell in the header, or **Notifications** (mark one or all as read) |
| 5 | Search System Information | **Search** (items, drives, departments, organizations, categories; admins and moderators also see accounts) |

### Campus User — `jordan2.davis@famu.edu` (8 of 8)

| # | Use case | Where to demonstrate it |
|---|---|---|
| 6 | List an Item | **List an item** |
| 7 | Search and Browse Available Items | **Browse items** (search and category filter) |
| 8 | Reserve or Claim an Item | **Browse items** → **Reserve item** |
| 9 | Arrange and Complete Exchange | **Exchanges** → **Schedule pickup** → both sides **Confirm** (also **Messages**) |
| 10 | Manage Listings and Reservations | **My listings** (remove) and **My reservations** (cancel) |
| 11 | Participate in Collection Drives | **Collection drives** → **Donate an item** |
| 12 | Report Item or Exchange Problem | **Report a problem** (listing, exchange, event or member) |
| 13 | View Personal Reuse History | **Reuse history** |

### Department Representative — `robert.hayes@famu.edu` (8 of 8)

| # | Use case | Where to demonstrate it |
|---|---|---|
| 14 | Manage Department Profile | **Department profile** |
| 15 | List Department Item | **Department inventory** → add listing |
| 16 | Search and Receive Items for Department | **Receive items** → **Reserve** |
| 17 | Manage Department Listings and Reservations | **Department inventory** (edit) and **Reservations** |
| 18 | Arrange Department Exchange | **Exchanges** |
| 19 | View Department Reuse History | **Reuse history** |
| 20 | Generate Department Activity Report | **Activity report** |
| 21 | Report Problem | **Report a problem** |

### Student Organization Representative — `jasmine1.carter@famu.edu` (9 of 9)

| # | Use case | Where to demonstrate it |
|---|---|---|
| 22 | Manage Organization Profile | **Organization profile** |
| 23 | List Organization Items | **Listings & reservations** → **List an organization item** |
| 24 | Reserve or Receive Items for Organization | **Receive items** → **Reserve** |
| 25 | Create Group Giveaway or Collection Drive | **Drives & giveaways** → **Create an event** |
| 26 | Manage Drive Donations | **Drives & giveaways** → **Accept donation** / **Decline** / **Offer to campus** |
| 27 | Manage Giveaway Distribution | **Drives & giveaways** → add an item to a giveaway → **Start event** → **Mark distributed** |
| 28 | Manage Organization Exchanges | **Exchanges** |
| 29 | View Organization Activity History | **Organization activity** and **Listings & reservations** |
| 30 | Generate Organization Activity Report | **Activity report** |

### Community Moderator — `marcus.johnson@famu.edu` (7 of 7)

| # | Use case | Where to demonstrate it |
|---|---|---|
| 31 | Review Reported Listings | **Reported listings** |
| 32 | Review Reported Users | **Reported users** (account status and report count) |
| 33 | Review Exchange Disputes | **Exchange problems** (reporting an exchange marks it Disputed) |
| 34 | Manage Moderation Cases | **Reported users** / **Drive reports** → **Open moderation case** → **Moderation cases** (findings, close) |
| 35 | Warn or Temporarily Restrict Users | **Moderation cases** → Action: Warning, or a Reservation, Listing or Messaging Restriction for N days |
| 36 | Review Collection Drive Reports | **Drive reports** |
| 37 | Escalate Serious Issues | **Moderation cases** → **Escalate case** |

### Administrator — `angela.brooks@famu.edu` (8 of 8)

| # | Use case | Where to demonstrate it |
|---|---|---|
| 38 | Manage User Accounts | **Manage the users** (activate or deactivate, with a reason) |
| 39 | Manage Departments and Student Organizations | **Departments & orgs** (add, approve, deactivate, representatives) |
| 40 | Manage Roles and Permissions | **Roles & permissions** (permission matrix and role changes) |
| 41 | Manage Categories | **Manage categories** |
| 42 | Review Reported Activity | **Review reports** (pending listings and reports) and **Escalated cases** |
| 43 | Monitor System Activity | **System activity** (7-day counts, activity feed, audit log) |
| 44 | Generate System-Usage and Reuse Reports | **Activity reports** (usage and reuse totals) |
| 45 | Manage System Configuration | **System settings** |

## Rules enforced

- Registration accepts only `@famu.edu` addresses; listing and reserving still require a verified email.
- An exchange completes only when both the giver and the receiver confirm. A database trigger then marks the reservation and the item Completed.
- Drive donations follow Pending → Accepted/Rejected → Available → Distributed. A donation cannot be distributed before it is accepted.
- A restriction blocks only its activity (reserving, listing or messaging) until its end date. Staff accounts cannot be restricted.
- Escalated cases are locked for moderators until an administrator closes them.
- Role changes and account status changes are written to `audit_log`. Administrators cannot change their own role or remove Administrator permissions.

## Setup

Load the database files in this order (`06` and `07` grant the Django account `rrrs_app` its table privileges):

```bash
cd "Sprint Cycles/Sprint Cycle 3/Database"
mysql -u root -p < 01_schema.sql
mysql -u root -p < 02_sample_data.sql
mysql -u root -p < 05_demo_passwords.sql
mysql -u root -p < 06_app_read_grants.sql
mysql -u root -p < 07_final_project_grants.sql
```

If `backend/.env` uses `DB_USER=root`, you can skip `06` and `07`.

Then start the backend (`python manage.py runserver`) and the frontend (`npm run dev`) as in earlier sprints.

## Tests

```bash
python "Sprint Cycles/Final Project/Testing/run_final_tests.py"
```

The suite runs 80 checks across the four parts. For each use case it covers a valid case, invalid data, and the wrong role. It then confirms the row in MySQL with a direct SELECT.

Results on a freshly loaded database are in `Testing/final_test_output.txt`:
- Final project: 80/80 checks passed.
- Sprint IV: 32/32 checks passed.
- Sprint V: 28/28 checks passed.
- Backend unit tests: 10/10 passed.
- Frontend tests: 19/19 passed.

The tests write real data, so reload the database before the demo. Run the Sprint IV and V scripts before the final suite, because Sprint IV expects exactly the 16 sample accounts.

In this local build, the verification link is shown on screen after registration instead of being emailed.
