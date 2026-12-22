from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_meeting_and_document_ui_uses_backend_endpoints():
    source = (ROOT / 'frontend' / 'collab-ui.js').read_text(encoding='utf-8')
    for endpoint in ('/api/meetings', '/api/documents', '/api/collaboration/migration'):
        assert endpoint in source
    assert 'data-meet-add' in source and 'data-doc-add' in source
    assert 'X-CSRFToken' in source


def test_collaboration_validation_initializes_optional_links():
    source = (ROOT / 'backend' / 'collaboration_api.py').read_text(encoding='utf-8')
    marker = 'def validate_doc_links(owner_id, department_id, project_id, task_id):'
    section = source.split(marker, 1)[1].split('def collaboration_snapshot', 1)[0]
    assert 'project = None' in section and 'task = None' in section


def test_frontend_keeps_existing_task_sync_and_design_entrypoint():
    html = (ROOT / 'frontend' / 'index.html').read_text(encoding='utf-8')
    assert '/static/tasks-sync.js' in html
    assert '/static/collab-ui.js' in html
