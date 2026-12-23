# Live data cleanup and reporting update

## Changes in this release

- Removed seeded demo tasks, projects, departments, employees, documents, activities, and events from the frontend's initial state.
- Stopped hydrating legacy `moha-v4` browser data into the workspace. This prevents prototype/demo records from reappearing or being offered for migration.
- Kept the existing storage key so pending task-sync queue entries remain addressable. On the first save, the previous browser cache is copied to `moha-v4-preclean-backup`; it is not imported into the live workspace.
- The authenticated `/api/bootstrap` response remains the source of truth for tasks, projects, departments, and employees. Existing backend authorization and database records are unchanged.
- Replaced fixed dashboard chart series with calculations over the currently synchronized task records: tasks due in the next seven days and task due-date counts over the previous six calendar months.
- Removed hard-coded week-over-week KPI percentages and sparklines, which were not supported by historical server data.
- Reports continue to filter the synchronized, permission-scoped task list. CSV now exports task title, project, all assignees, priority, status, progress, and due date.
- Workload reporting counts all assigned employees, including secondary assignees.
- Pending approvals KPI is refreshed from the live approvals endpoint for managers/admins.
- Disabled legacy browser collaboration migration so old demo meetings/documents cannot be imported accidentally.

## Data safety

No database rows, users, passwords, sessions, environment variables, or Render settings were changed. No database reset or destructive migration is included. The previous browser cache is backed up locally once before the new state is saved.

## Verification

- JavaScript syntax checks passed for `index.html`, `tasks-sync.js`, and `collab-ui.js`.
- Python bytecode compilation passed for backend modules and `run.py`.
- 13 static tests passed, including the existing multi-assignee and collaboration static tests plus the new live-data cleanup checks.
- Full backend integration tests could not run in this environment because Flask and the project's Python dependencies are not installed. A live Render/database test is still required after deployment.

## Reporting scope

Task/project/assignee reporting is based on the authenticated bootstrap payload, which is permission-scoped by the backend. The dashboard charts now describe due-date volume, not completion throughput, because the current task payload does not expose a reliable completed-at timestamp for historical throughput analysis.
