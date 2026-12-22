# Stage 4.1: reliability and approvals

## Implemented and tested
- Approval Center (button at the bottom of the screen): pending requests, history, approve / reject with required reason, self-approval blocked, employee notification, audit entry. Rejection returns the task to "in progress".
- Persistent pending-changes queue with retry, conflict dialog and sync status. Discarding your own change needs confirmation and keeps a copy in the browser.
- Expired sessions now return 401 instead of a login page that looked like success.
- Stale delete and comment writes are rejected; a second browser cannot migrate duplicate tasks; failed migration rolls back.

## Implemented, not specifically tested
- Reassigning a task cancels its pending approval.
- The assistant cannot change a closed task for an employee.

## Modified files
backend/app.py, backend/tasks_api.py, frontend/tasks-sync.js, tests/test_assistant.py.
New: tests/test_stage41.py, tests/e2e_roles.py, this report, STAGE4_1_TEST_LOG.txt.

## Known limitations (Stage 4.1 is not fully complete)
- Backup recovery was NOT verified and there is no restore tool. Back up the database file (or use pg_dump) before upgrading.
- The page cannot be opened or reloaded while the server is down (no service worker). Queued changes survive and are sent on the next load.
- Projects, departments and employees edited in the UI are still not saved to the server.
- Task dependency IDs are not validated; no rate limiting; no security review.
- Upgrade tested from a Stage 2 SQLite database only, not an existing PostgreSQL one.
- Browser tests used Chromium with Chart.js stubbed; no real phone, and no layout check beyond horizontal overflow.
