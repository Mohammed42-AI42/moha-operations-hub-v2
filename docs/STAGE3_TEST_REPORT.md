# Stage 3: model provider abstraction

Run: `python -m pytest -q` (from the project root; needs pytest).

Fixed: confirm crashed on SQLite; managers without a department saw unassigned tasks;
deactivated users kept their session; duplicate and stale drafts were applied;
offline "100%" was saved as 99% instead of requesting approval.

New: `backend/model_provider.py` (none / local / openai). `openai` package no longer needed.

Not tested: a real local or OpenAI model, PostgreSQL, the browser UI.
Model licenses depend on the model you choose; record it before deployment.
