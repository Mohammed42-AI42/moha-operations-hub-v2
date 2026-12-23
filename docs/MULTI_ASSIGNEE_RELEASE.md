# Multiple assignees release notes

## Included
- Task API supports `assignee_ids` while retaining `assignee_id` as the primary/legacy assignee.
- The task form supports selecting multiple active employees when creating and editing a task.
- The browser sync payload sends both the primary assignee and the full assignee list.
- Bootstrap restores all assignee IDs from the server response.
- Employee task visibility and client-side workspace filters include secondary assignees.
- Task cards, details, employee workload, activity context, and department reporting include secondary assignees.

## Database migration
The association table `task_assignees` is part of SQLAlchemy metadata. Application startup calls `db.create_all()`, which creates this new table without deleting existing task records. Existing `assignee_id` values remain the primary assignee for legacy compatibility.

## Verification performed locally
- Python compile checks: passed.
- JavaScript syntax checks for inline frontend scripts and `tasks-sync.js`: passed.
- Static multi-assignee and Stage 4.4 checks: see test run results in the release audit.

## Not yet verified
- Full Flask API tests could not be collected in the current environment because Flask dependencies are not installed.
- PostgreSQL migration and multi-user behavior have not been tested against Render or a staging database.
- No production database was changed and no Render deployment was performed.
