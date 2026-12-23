from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_task_model_has_many_to_many_assignees():
    source = (ROOT / "backend" / "app.py").read_text(encoding="utf-8")
    assert '"task_assignees"' in source
    assert 'secondary=task_assignees' in source


def test_api_accepts_and_returns_multiple_assignees():
    source = (ROOT / "backend" / "tasks_api.py").read_text(encoding="utf-8")
    assert '"assignee_ids"' in source
    assert 't.assignees = [u for u in people if u.id != primary.id]' in source
    assert '"assignee_ids": list(dict.fromkeys' in source


def test_employee_access_includes_secondary_assignees():
    app = (ROOT / "backend" / "app.py").read_text(encoding="utf-8")
    tasks = (ROOT / "backend" / "tasks_api.py").read_text(encoding="utf-8")
    assert 'Task.assignees.any(User.id == current_user.id)' in app
    assert 'not any(u.id == current_user.id for u in t.assignees)' in tasks


def test_frontend_supports_multi_select_and_sync_payload():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    sync = (ROOT / "frontend" / "tasks-sync.js").read_text(encoding="utf-8")
    assert "['assigneeIds','multi'" in html
    assert 'select name="${n}" multiple' in html
    assert "s.data[el.name]=[...el.selectedOptions].map(o=>o.value)" in html
    assert "assignee_ids:(x.assigneeIds?.length?x.assigneeIds:[x.assigneeId]).filter(Boolean)" in sync
    assert "assigneeIds:t.assignee_ids||[t.assignee_id]" in sync


def test_frontend_employee_scope_includes_secondary_assignees():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert "(x.assigneeIds||[]).includes(u.id)" in html
    assert "assignedNames(x)" in html
