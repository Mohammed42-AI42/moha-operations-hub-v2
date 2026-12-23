from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_frontend_starts_without_demo_records():
    html = (ROOT / 'frontend' / 'index.html').read_text(encoding='utf-8')
    for marker in ('Demo User', 'مستخدم تجريبي', '@example.com', 'التحول الرقمي', 'Sara assigned you a new task'):
        assert marker not in html
    assert 'const P=[];' in html
    assert 'const api={tasks:[],acts:[],events:[],depts:[],people:[],docs:[],miles:[],log:[],pending:0};' in html


def test_old_local_demo_cache_is_not_hydrated_and_is_backed_up():
    html = (ROOT / 'frontend' / 'index.html').read_text(encoding='utf-8')
    assert 'Legacy browser cache is deliberately not hydrated' in html
    assert "KEY+'-preclean-backup'" in html
    assert "localStorage.getItem(KEY),z=JSON.parse(raw)" not in html


def test_dashboard_charts_use_live_task_records_not_literal_demo_series():
    html = (ROOT / 'frontend' / 'index.html').read_text(encoding='utf-8')
    assert 'api.tasks.filter(x=>x.due===i).length' in html
    assert 'monthCounts=monthStarts.map(d=>api.tasks.filter' in html
    assert 'data:[8,12,9,15,11]' not in html
    assert '62,68,65,74,79,86' not in html


def test_reports_and_csv_use_server_synchronized_task_records():
    html = (ROOT / 'frontend' / 'index.html').read_text(encoding='utf-8')
    sync = (ROOT / 'frontend' / 'tasks-sync.js').read_text(encoding='utf-8')
    assert 'api.tasks.filter(x=>' in html
    assert "call('GET','/api/bootstrap')" in sync
    assert 'assigneeIds||[x.assigneeId]' in html
    assert "a.download='moha-report.csv'" in html


def test_legacy_collaboration_migration_is_disabled_to_prevent_demo_import():
    source = (ROOT / 'frontend' / 'collab-ui.js').read_text(encoding='utf-8')
    assert 'function legacyAvailable(){ return false; }' in source
