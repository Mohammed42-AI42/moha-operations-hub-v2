# Stage 4.3 (partial)

## Done and tested
- Backup/restore for SQLite and PostgreSQL: checksum, refuses without `--yes`, saves current data first, single transaction.
- Admin page `/admin` (button "الإدارة"): set/reset passwords, activate/deactivate, unified activity log with search and type filter.
- A password change ends that user's old sessions. `POST /api/account/password` lets a user change their own (API only).
- Milestones saved on the server; task milestone and dependency IDs validated; circular dependencies rejected.
- Migration preview lists records to create, conflicts and records that will not be imported. Server values are never overwritten.
- CSRF verified on; security headers and CSP; rate limit stored in the database (shared between processes).

## Not done
Meetings; document upload/download; separate Arabic/English names; project status and department fields in the UI.
Meetings and documents remain in the browser and are NOT in server backups.

## Backup and restore
    export FLASK_APP=backend.app      # and DATABASE_URL
    flask backup backups/moha-YYYYMMDD.json
    flask restore backups/moha-YYYYMMDD.json          # validates only
    flask restore backups/moha-YYYYMMDD.json --yes    # replaces ALL data
Stop the web app before restoring. Backup files contain password hashes and personal data: store them protected.
Restore accepts backups of the same or an older column set. After a restore, have users reload and sign in again.

## Migration notes
Sign in as admin in the browser holding the data. Accounts are never created automatically.
If that browser already ran the Stage 4.2 migration, projects that existed only there were removed from the working copy;
they remain in the browser key ending `-pre42` and are not imported automatically.
Existing sessions are signed out once after upgrading.

## Limitations
- CSP still allows inline scripts, because the current interface uses them.
- Behind a reverse proxy, configure forwarded client IPs or all users share one rate limit.
- Audit records have no write API, but a database administrator can change them.
- Not tested: real phones, load, multiple live server processes, restoring a large database. No external security review.

## Files
New: backend/backup.py, frontend/admin.html, tests/test_stage43.py, tests/cli_backup.sh.
Modified: backend/app.py, org_api.py, tasks_api.py, frontend/tasks-sync.js, tests/e2e_org.py, tests/e2e_roles.py.
