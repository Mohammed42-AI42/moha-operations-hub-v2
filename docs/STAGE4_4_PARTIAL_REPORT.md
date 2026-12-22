# MOHA Phase 6 — Stage 4.4 (partial)

## Implemented in this delivery

- Added persistent `Meeting` and `DocumentRecord` database models.
- Added `/api/meetings` list/create/read/update/soft-delete endpoints with optimistic version checks and role/department authorization.
- Added `/api/documents` list/create/read/update/soft-delete endpoints and authenticated file download.
- Document uploads are limited to 20 MB and an explicit allowlist. PDF, image, and Office formats receive basic signature checks; files are served as attachments with `nosniff` and `private, no-store`.
- Document file bytes are stored in the same database as a binary column. The JSON backup format now base64-encodes binary fields, so database backup/restore includes uploaded file contents.
- Added unified activity records for meeting/document operations.
- Added separate `name_ar` and `name_en` columns to users, departments, and projects. Existing schema upgrade logic adds the nullable columns.
- Added Arabic/English name fields to employee/department/project editing and project status/department fields to the project form.
- Added project status validation.

## Not completed

- The existing meeting and document browser forms still use browser-side data and have not yet been connected to the new APIs.
- Existing browser meetings/documents have not been migrated.
- File upload is available through the API but no upload control has been added to the document screen.
- No end-to-end browser tests for meetings/documents or real file downloads have been executed.
- No PostgreSQL runtime test or security review has been executed in this environment.

## Static validation

- Python `compileall`: passed.
- `node --check` for `frontend/tasks-sync.js`: passed.
- `node --check` for all inline scripts in `frontend/index.html`: passed.
- Runtime pytest could not be run because Flask dependencies were not installed and the package index was unreachable from this environment.

## Important operational note

Backups now contain document file bytes as base64. Backup size will increase with uploaded documents. Keep backup files protected because they contain personal data, password hashes, and potentially confidential attachments.
