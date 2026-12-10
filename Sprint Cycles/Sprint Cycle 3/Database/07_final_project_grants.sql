-- Final project: extra privileges for the Django account (run after 06_app_read_grants.sql).
-- Each section matches the use cases added by one team member.

-- All roles (registration, profile management, notifications)
GRANT INSERT ON rattler_resource_rescue.user TO 'rrrs_app'@'%';
GRANT UPDATE (first_name, last_name, password_hash, email_verified_at) ON rattler_resource_rescue.user TO 'rrrs_app'@'%';
GRANT INSERT, UPDATE (is_read) ON rattler_resource_rescue.notification TO 'rrrs_app'@'%';

-- Campus User and Department Representative (exchanges, drives, problem reports, receiving items)
GRANT INSERT, UPDATE ON rattler_resource_rescue.exchange TO 'rrrs_app'@'%';
GRANT UPDATE ON rattler_resource_rescue.reservation TO 'rrrs_app'@'%';
GRANT INSERT ON rattler_resource_rescue.report TO 'rrrs_app'@'%';
GRANT INSERT ON rattler_resource_rescue.event_item TO 'rrrs_app'@'%';
GRANT INSERT ON rattler_resource_rescue.item_image TO 'rrrs_app'@'%';

-- Student Organization Representative (drive donations, giveaway distribution, event status)
GRANT UPDATE ON rattler_resource_rescue.event_item TO 'rrrs_app'@'%';
GRANT UPDATE (status) ON rattler_resource_rescue.collection_event TO 'rrrs_app'@'%';
