# MOHA — Phase 6 Stage 2 (AI Assistant backend foundation)

This package adds an authenticated Flask backend and an assistant panel to the existing MOHA frontend prototype.

## What is included
- Flask backend with SQLite for local development and PostgreSQL support through `DATABASE_URL`.
- Session-based login, password hashing, CSRF protection, and server-side roles (`admin`, `manager`, `employee`).
- Task visibility: employees see only assigned tasks; managers see their department; admins see all tasks.
- Assistant chat endpoint. If `OPENAI_API_KEY` is configured, the model parses Arabic/English requests into a constrained JSON proposal. The server checks task visibility and allowed fields.
- A proposal is stored server-side and expires after 15 minutes. No task update is written until the user confirms.
- Final completion requests create a manager approval instead of closing the task directly.
- Audit log stores actor, action, old values, new values, note, and timestamp.
- Assistant panel embedded in `frontend/index.html`.

## Important current limitation
The original MOHA HTML is still a browser-local prototype for its existing dashboard data. The new assistant reads and updates the backend database, **not the old localStorage demo records**. This package is an integration foundation, not yet a complete migration of every existing screen to the shared database. Do not enter real organizational data until you complete the migration, configure secrets/HTTPS, and perform a security review.

## Run locally (Windows PowerShell)
```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
Copy-Item .env.example .env
# Edit .env: set a long random MOHA_SECRET_KEY and optionally OPENAI_API_KEY
$env:FLASK_APP = "backend.app"
flask init-db
flask create-user
py run.py
```
Open http://127.0.0.1:5000/login and sign in. Then open the MOHA dashboard. The first user can be created with role `admin`.

## Add initial records
The backend currently exposes a data model but does not import browser localStorage demo records automatically. Create departments, projects, and tasks through a future admin data-management screen or a controlled migration script. Never treat the sample records in the HTML as live work records.

## Assistant behavior
- It answers only from tasks visible to the signed-in user.
- It does not invent progress percentages. A percentage is accepted only when explicitly stated.
- It creates a preview before any write.
- Employee completion requests are routed to manager approval.
- A manager/admin can review pending closure requests through `GET /api/approvals` and decide through `POST /api/approvals/<id>/decision`.

## API overview
- `GET /api/auth/me`
- `GET /api/tasks`
- `POST /api/assistant/chat` with `{ "message": "..." }`
- `POST /api/assistant/confirm` with `{ "draft_id": "..." }`
- `POST /api/assistant/cancel` with `{ "draft_id": "..." }`
- `POST /api/admin/departments`, `/api/admin/projects`, `/api/admin/users`, `/api/admin/tasks` (admin only; create initial shared records)
- `GET /api/tasks/<task_id>/history`
- `GET /api/approvals` (manager/admin)
- `POST /api/approvals/<id>/decision` (manager/admin)

## Before deployment
1. Set a strong `MOHA_SECRET_KEY`; never use the example value.
2. Use PostgreSQL and HTTPS; set `MOHA_HTTPS=1` behind a correctly configured TLS proxy.
3. Restrict database/network access, set backups, and configure monitoring.
4. Add rate limits, account lockout/MFA, password reset, session expiry, security headers, and a formal security review.
5. Finish migrating all dashboard CRUD operations from localStorage to backend APIs before operational use.


## Stage 4.4 (partial): meetings and documents API

The Stage 4.4 work adds authenticated `/api/meetings` and `/api/documents` endpoints.
Meetings support versioned create/read/update/soft-delete operations and role-scoped access.
Documents support metadata plus optional uploads (20 MB maximum, extension and signature checks),
role-scoped downloads, soft deletion, and SHA-256 metadata. Document bytes are stored in the
existing database so the existing JSON backup/restore mechanism includes them.

Project, department, and employee records now expose `name_ar` and `name_en`; project status
and department are editable from the existing project form. This is a partial stage: the current
meeting/document browser forms have not yet been switched from local browser persistence to the
new APIs, and their existing browser records are not migrated automatically.

## Multiple employees per transaction (release work)

Tasks now support multiple assignees while retaining `assignee_id` as the primary/legacy assignee for compatibility. The new `assignee_ids` API field accepts a non-empty array of user IDs (or existing external user keys such as `u12`). The task response includes `assignee_ids` and `assignees`. Employee visibility, task access, document access, and project visibility include secondary assignees. Existing records remain assigned to their original primary assignee; the new `task_assignees` table is created by SQLAlchemy `create_all()` without rewriting existing task rows.

Example task payload:
```json
{"title":"معاملة مشتركة","assignee_ids":["u12","u15"],"due_date":"2026-12-30"}
```

For existing Render databases, deploy the code and allow the app's startup `db.create_all()` to create the new association table. Do not manually delete or reset existing tables. Verify this migration against a staging database before production deployment.
