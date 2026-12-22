# Stage 4.2 (partial): departments, employees, projects

## Done
- CRUD APIs `/api/org/{departments|users|projects}`; UI edits now save to the same database through the existing sync queue.
- Admin manages everything; a manager manages projects of their own department; employees are read-only.
- Deactivate/reactivate uses the employee status field (active/off). Deactivation is refused while tasks are open.
- A department with records can be deleted only with `?move_to=<id>` (API only).
- Read-only `/api/activity` (admin) for org changes; task changes stay in the task audit log. No screen for either log.
- Rate limit on writes and login (per process).

## Not done
Milestones, Gantt and dependency validation (including cycle checks); meetings and documents; unified activity log;
migration of those modules; backup restore tool and recovery test. These stay in the browser.

## Migration
1. Back up the database (SQLite file copy, or pg_dump).
2. Install and start the new code; columns are added automatically.
3. Sign in as admin in the browser that holds the data and accept the prompt. It downloads `moha-org-backup.json`
   and fills only EMPTY server fields. It runs once. Existing server values win.
Projects or employees that exist only in that browser (not on the server) are not imported by this step.
Rollback: restore the database backup from step 1.

## New employees
Accounts created from the UI cannot sign in until an admin sets a password:
`PATCH /api/org/users/{id}` with `{"version": n, "password": "..."}`. There is no screen for this.

## Other limitations
- Project status and department can be set only through the API; the UI has no fields for them.
- One name per record on the server (no separate Arabic and English).
- Added columns on upgraded databases have no foreign keys or indexes; references are checked in code.
- Not tested: CSRF (disabled in unit tests), real phones, load. No security review.

## Files
New: backend/org_api.py, tests/test_org.py, tests/e2e_org.py.
Modified: backend/app.py, backend/tasks_api.py, frontend/tasks-sync.js, tests/test_assistant.py.
