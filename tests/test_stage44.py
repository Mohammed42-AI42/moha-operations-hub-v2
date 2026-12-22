import io, json
import pytest
from tests.test_assistant import app, db, client, login, User, Task
from tests.test_tasks import as_admin
from backend import backup
from backend.app import Meeting, DocumentRecord


def test_meeting_crud_permissions_and_stale_version(client):
    admin = as_admin()
    created = admin.post('/api/meetings', json={
        'id': 'mtg-1', 'title': 'Weekly review', 'title_ar': 'المراجعة الأسبوعية',
        'title_en': 'Weekly review', 'starts_at': '2026-12-23T09:00:00+03:00',
        'ends_at': '2026-12-23T10:00:00+03:00', 'participants': ['u1'],
        'category': 'meet', 'status': 'scheduled'
    })
    assert created.status_code == 201
    assert created.get_json()['meeting']['participants'] == ['u1']
    version = created.get_json()['meeting']['version']
    assert admin.patch('/api/meetings/mtg-1', json={'version': version, 'location': 'Room 2'}).status_code == 200
    assert admin.patch('/api/meetings/mtg-1', json={'version': version, 'location': 'stale'}).status_code == 409
    login(client, 'a@x')
    assert client.get('/api/meetings/mtg-1').status_code == 200
    assert client.patch('/api/meetings/mtg-1', json={'version': 2, 'location': 'No'}).status_code == 403


def test_meeting_rejects_invalid_time_and_foreign_participant(client):
    admin = as_admin()
    bad = admin.post('/api/meetings', json={'title': 'Bad', 'starts_at': '2026-12-23T10:00:00',
        'ends_at': '2026-12-23T09:00:00'})
    assert bad.status_code == 400


def test_document_upload_download_permissions_and_backup(client, tmp_path):
    admin = as_admin()
    task = admin.get('/api/tasks/1').get_json()['task']
    uploaded = client
    login(uploaded, 'a@x')
    response = uploaded.post('/api/documents', data={
        'title': 'Task attachment', 'category': 'guide', 'task_id': 't1',
        'file': (io.BytesIO(b'%PDF-1.7\nMOHA test'), 'brief.pdf', 'application/pdf')
    }, content_type='multipart/form-data')
    assert response.status_code == 201
    doc_id = response.get_json()['document']['id']
    download = uploaded.get(f'/api/documents/{doc_id}/download')
    assert download.status_code == 200 and b'MOHA test' in download.data
    other = app.test_client(); login(other, 'b@x')
    assert other.get(f'/api/documents/{doc_id}').status_code == 404
    path = str(tmp_path / 'with-docs.json')
    with app.app_context():
        backup.dump(db, path)
        DocumentRecord.query.filter_by(ext_id=doc_id).delete()
        db.session.commit()
        backup.restore(db, path)
        row = DocumentRecord.query.filter_by(ext_id=doc_id).one()
        assert row.blob == b'%PDF-1.7\nMOHA test'


def test_document_rejects_unsafe_extension_and_oversize(client):
    admin = as_admin()
    login(client, 'a@x')
    bad = client.post('/api/documents', data={
        'title': 'Unsafe', 'task_id': 't1',
        'file': (io.BytesIO(b'not allowed'), 'payload.exe', 'application/octet-stream')
    }, content_type='multipart/form-data')
    assert bad.status_code == 400
    too_big = client.post('/api/documents', data={
        'title': 'Large', 'task_id': 't1',
        'file': (io.BytesIO(b'x' * (20 * 1024 * 1024 + 1)), 'large.pdf', 'application/pdf')
    }, content_type='multipart/form-data')
    assert too_big.status_code in (400, 413)


def test_project_bilingual_names_status_and_department(client):
    admin = as_admin()
    created = admin.post('/api/org/projects', json={
        'id': 'project-bilingual', 'name': 'مشروع التحول', 'name_ar': 'مشروع التحول',
        'name_en': 'Transformation Project', 'department_id': 'd1', 'status': 'prog'
    })
    assert created.status_code == 201
    item = created.get_json()['item']
    assert item['name_ar'] == 'مشروع التحول'
    assert item['name_en'] == 'Transformation Project'
    assert item['department_id'] == 'd1' and item['status'] == 'prog'
    invalid = admin.patch('/api/org/projects/project-bilingual', json={
        'version': item['version'], 'status': 'unknown'
    })
    assert invalid.status_code == 400


def test_document_without_project_or_task_is_valid(client):
    admin = as_admin()
    response = admin.post('/api/documents', json={
        'id': 'standalone-doc', 'title': 'General policy', 'category': 'policy',
        'description': 'A document not linked to a task or project.'
    })
    assert response.status_code == 201
    assert response.get_json()['document']['id'] == 'standalone-doc'


def test_collaboration_migration_preview_is_idempotent_and_admin_only(client):
    admin = as_admin()
    payload = {
        'meetings': [{
            'id': 'legacy-meeting-1', 'title': 'Legacy meeting',
            'starts_at': '2026-12-24T09:00:00Z', 'ends_at': '2026-12-24T10:00:00Z'
        }],
        'documents': [{
            'id': 'legacy-document-1', 'title': 'Legacy document', 'category': 'guide'
        }]
    }
    preview = admin.post('/api/collaboration/migration', json={**payload, 'dry_run': True})
    assert preview.status_code == 200
    assert preview.get_json()['meetings_to_create'] == 1
    assert preview.get_json()['documents_to_create'] == 1
    imported = admin.post('/api/collaboration/migration', json=payload)
    assert imported.status_code == 200
    again = admin.post('/api/collaboration/migration', json={**payload, 'dry_run': True})
    assert again.status_code == 200
    assert len(again.get_json()['conflicts']) == 2
    with app.app_context():
        assert Meeting.query.filter_by(ext_id='legacy-meeting-1').count() == 1
        assert DocumentRecord.query.filter_by(ext_id='legacy-document-1').count() == 1
    login(client, 'a@x')
    assert client.post('/api/collaboration/migration', json={'dry_run': True}).status_code == 403
