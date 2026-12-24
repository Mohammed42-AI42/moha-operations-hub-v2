# Copyright (c) 2026 Mohammed Ayed Alharthi (محمد عايض الحارثي).
# All rights reserved for the author's original contributions to MOHA.
# Third-party libraries and components remain subject to their respective licenses.
# Authorship/ownership claims must match the actual human contributions and agreements.

"""Secure, idempotent Excel import for MOHA transactions."""
import json, os, re, tempfile
from datetime import date, datetime, timezone
from flask import jsonify, request, render_template_string
from flask_login import current_user, login_required
from flask_wtf.csrf import generate_csrf
from openpyxl import load_workbook
from sqlalchemy import inspect, text

ALIASES = {
    "ابراهيم": ["إبراهيم", "ابراهيم", "إبراهيم بن زياد", "ابراهيم بن زياد"],
    "بدر": ["بدر", "بدر التمياط"],
    "بيان": ["بيان", "بيان آل شيبان"],
    "خلود": ["خلود", "خلود اليوسف"],
    "محمد": ["محمد", "محمد الحارثي"],
}
MINISTRY_REPLACEMENTS = [
    ("وزارة الموارد البشرية والتنمية الاجتماعية", "وزارة م ب"),
    ("وزارة الموارد البشرية", "وزارة م ب"),
    ("وزارة المالية", "وزارة م"),
]
DEPARTMENT = "إدارة الاستراتيجية وتقييم الأداء"

def scrub(value):
    value = str(value or "")
    for source, target in MINISTRY_REPLACEMENTS:
        value = value.replace(source, target)
    return value

def norm(value):
    value = re.sub(r"\s+", " ", str(value or "").strip()).casefold()
    return value.translate(str.maketrans({"أ":"ا","إ":"ا","آ":"ا","ٱ":"ا","ى":"ي","ة":"ه"}))

def parse_workbook(stream, db, models):
    wb = load_workbook(stream, read_only=True, data_only=True)
    required = {"Transactions", "Assignment_Map"}
    if not required.issubset(set(wb.sheetnames)):
        raise ValueError("ملف Excel لا يحتوي على الأوراق المطلوبة")
    def rows(sheet):
        it = sheet.iter_rows(values_only=True)
        headers = [str(x).strip() if x is not None else "" for x in next(it)]
        return [dict(zip(headers, r)) for r in it if any(v is not None for v in r)]
    tx_rows = rows(wb["Transactions"])
    as_rows = rows(wb["Assignment_Map"])
    users = models["User"].query.filter_by(active=True).all()
    name_map = {}
    for user in users:
        name_map[norm(user.name)] = user
        if user.name_ar: name_map[norm(user.name_ar)] = user
    for canonical, aliases in ALIASES.items():
        match = next((u for u in users if norm(u.name) == norm(canonical) or norm(u.name_ar) == norm(canonical)), None)
        if match:
            for alias in aliases: name_map[norm(alias)] = match
    department = models["Department"].query.filter_by(name=DEPARTMENT).first()
    if not department: raise ValueError("الإدارة المطلوبة غير موجودة في قاعدة البيانات")
    assignments = {}
    for row in as_rows:
        tid, person = str(row.get("transaction_id") or "").strip(), str(row.get("الموظف") or "").strip()
        user = name_map.get(norm(person))
        if not tid or not user:
            raise ValueError("تعذر مطابقة موظف في Assignment_Map: " + (person or "اسم فارغ"))
        if user.department_id is None or user.department_id != department.id:
            raise ValueError("حساب الموظف خارج الإدارة المحددة: " + person)
        assignments.setdefault(tid, [])
        if user.id not in [u.id for u in assignments[tid]]: assignments[tid].append(user)
    if len(tx_rows) != 43 or len(as_rows) != 82:
        raise ValueError(f"عدد الصفوف غير مطابق: المعاملات {len(tx_rows)}، الإسنادات {len(as_rows)}")
    result, seen = [], set()
    for row in tx_rows:
        tid = str(row.get("transaction_id") or "").strip()
        if not tid or tid in seen: raise ValueError("معرّف معاملة مفقود أو مكرر: " + tid)
        seen.add(tid)
        people = assignments.get(tid, [])
        if not people: raise ValueError("لا يوجد إسناد للمعاملة: " + tid)
        if any(u.department_id != department.id for u in people): raise ValueError("إسناد خارج الإدارة: " + tid)
        raw_due = str(row.get("التاريخ / الدورية") or "").strip()
        due = None
        try:
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_due): due = date.fromisoformat(raw_due)
        except ValueError: due = None
        try: progress = int(float(row.get("نسبة الإنجاز %") or 0))
        except (ValueError, TypeError): raise ValueError("نسبة إنجاز غير صالحة: " + tid)
        if not 0 <= progress <= 100: raise ValueError("نسبة الإنجاز خارج النطاق: " + tid)
        title = scrub(row.get("مسمى المعاملة"))
        description = scrub(row.get("وصف الإنجاز"))
        meta = {
            "source_id": tid,
            "category": scrub(row.get("التصنيف")),
            "source_due_text": raw_due,
            "source_row": row.get("رقم المصدر الأصلي"),
            "verification": scrub(row.get("حالة التحقق")),
            "import_status": "needs_admin_review",
        }
        description = (description + "\n\n[MOHA_IMPORT_METADATA] " + json.dumps(meta, ensure_ascii=False))[:5000]
        result.append({
            "id": tid, "title": title[:240], "description": description,
            "department_id": department.id, "assignees": people,
            "primary": people[0], "progress": progress,
            "status": "review" if progress == 100 else ("in_progress" if progress > 0 else "new"),
            "due_date": due, "approval": progress == 100,
        })
    if set(assignments) != seen:
        raise ValueError("يوجد إسناد لمعرّف معاملة غير موجود في ورقة Transactions")
    return result

def register(app, db, models, backup):
    @app.get("/admin/import")
    @login_required
    def import_page():
        if current_user.role != "admin": return jsonify(error="للمسؤول فقط"), 403
        return render_template_string("""
        <!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
        <title>استيراد MOHA</title><style>body{font-family:Tahoma;background:#f4f6fb;margin:30px;color:#182338}.box{max-width:760px;margin:auto;background:white;padding:26px;border-radius:14px}button,input{padding:12px;margin:8px 0}button{background:#2457d6;color:white;border:0;border-radius:8px;cursor:pointer}.danger{background:#a22}pre{white-space:pre-wrap;background:#f3f5f9;padding:16px;border-radius:8px}</style>
        <div class="box"><h2>استيراد معاملات MOHA</h2><p>ارفع ملف Excel السري. ستتم المعاينة أولاً دون تعديل البيانات.</p>
        <input id="file" type="file" accept=".xlsx"><button onclick="send('preview')">معاينة فقط</button><button id="commit" class="danger" disabled onclick="send('commit')">اعتماد الاستيراد</button><pre id="out">بانتظار اختيار الملف.</pre></div>
        <script>let last=null;async function send(action){const f=document.getElementById('file').files[0];if(!f){alert('اختر ملف Excel');return}const d=new FormData();d.append('file',f);d.append('action',action);const r=await fetch('/api/admin/excel-import',{method:'POST',headers:{'X-CSRFToken':'{{ csrf_token() }}'},body:d});const j=await r.json();document.getElementById('out').textContent=JSON.stringify(j,null,2);if(action==='preview'&&r.ok&&j.ready){last=j;document.getElementById('commit').disabled=false}else{document.getElementById('commit').disabled=true}if(action==='commit'&&r.ok)document.getElementById('commit').disabled=true}</script></html>
        """)
    @app.post("/api/admin/excel-import")
    @login_required
    def excel_import():
        if current_user.role != "admin": return jsonify(error="للمسؤول فقط"), 403
        upload = request.files.get("file")
        if not upload or not upload.filename.lower().endswith(".xlsx"):
            return jsonify(error="ارفع ملف XLSX صالحاً"), 400
        action = request.form.get("action", "preview")
        if action not in ("preview", "commit"): return jsonify(error="إجراء غير صالح"), 400
        try:
            parsed = parse_workbook(upload.stream, db, models)
            existing = {x.ext_id: x for x in models["Task"].query.filter(models["Task"].ext_id.in_([t["id"] for t in parsed])).all()}
            duplicates = sorted(existing)
            if action == "preview":
                demo = models["Task"].query.filter_by(ext_id="r9o6rvo").first()
                demo_info = None if not demo else {"id": demo.id, "title": demo.title, "deleted": bool(demo.deleted_at)}
                shared = sum(1 for t in parsed if len(t["assignees"]) > 1)
                return jsonify(ready=True, transactions=len(parsed), assignments=sum(len(t["assignees"]) for t in parsed),
                    shared_transactions=shared, already_imported=duplicates,
                    new_transactions=len(parsed)-len(duplicates), pending_manager_approval=sum(1 for t in parsed if t["approval"]),
                    ministry_scrubbing="applied to titles, descriptions and imported metadata",
                    demo_transaction=demo_info, message="معاينة فقط؛ لم يتم تعديل قاعدة البيانات.")
            if duplicates:
                return jsonify(error="توجد معرفات مستوردة مسبقاً؛ أوقفنا العملية لمنع التكرار", duplicates=duplicates), 409
            # Full database snapshot is stored in the protected migration_backup table before writes.
            fd, path = tempfile.mkstemp(prefix="moha-pre-import-", suffix=".json")
            os.close(fd)
            os.unlink(path)
            try:
                backup.dump(db, path)
                with open(path, "r", encoding="utf-8") as f: snapshot = f.read()
            finally:
                try: os.unlink(path)
                except OSError: pass
            with db.session.begin_nested():
                # Keep PostgreSQL serial sequence aligned with existing backup rows.
                if db.engine.dialect.name == "postgresql":
                    db.session.execute(text("SELECT setval(pg_get_serial_sequence(\'\"migration_backup\"\', \'id\'), COALESCE((SELECT MAX(id) FROM migration_backup), 0) + 1, false)"))
                db.session.add(models["MigrationBackup"](user_id=current_user.id, payload=snapshot))
                db.session.flush()
                for src in parsed:
                    task = models["Task"](ext_id=src["id"], title=src["title"], description=src["description"],
                        department_id=src["department_id"], assignee_id=src["primary"].id,
                        assignees=[u for u in src["assignees"] if u.id != src["primary"].id],
                        progress=src["progress"], status=src["status"], due_date=src["due_date"])
                    db.session.add(task); db.session.flush()
                    db.session.add(models["AuditLog"](actor_id=current_user.id, task_id=task.id, action="excel_imported",
                        old_values="{}", new_values=json.dumps({"external_id":src["id"],"progress":src["progress"],"status":src["status"]}, ensure_ascii=False),
                        note="Imported from confidential workbook; pending administrator verification."))
                    if src["approval"]:
                        requester = next((u for u in src["assignees"] if u.role == "employee"), src["primary"])
                        db.session.add(models["Approval"](task_id=task.id, requested_by=requester.id,
                            status="pending", note="نسبة الإنجاز 100%؛ بانتظار اعتماد المدير."))
                demo = models["Task"].query.filter_by(ext_id="r9o6rvo").first()
                if demo and not demo.deleted_at:
                    demo.deleted_at = datetime.now(timezone.utc)
                    db.session.add(models["AuditLog"](actor_id=current_user.id, task_id=demo.id, action="demo_archived",
                        old_values=json.dumps({"deleted_at":None}), new_values=json.dumps({"deleted_at":"archived"}),
                        note="Archived demo task after pre-import backup."))
            db.session.commit()
            return jsonify(ok=True, imported=len(parsed), assignments=sum(len(t["assignees"]) for t in parsed),
                shared_transactions=sum(1 for t in parsed if len(t["assignees"]) > 1),
                pending_manager_approval=sum(1 for t in parsed if t["approval"]),
                backup_saved=True, demo_archived=True)
        except Exception as exc:
            db.session.rollback()
            app.logger.exception("MOHA Excel import failed")
            return jsonify(error="فشل الاستيراد وتم التراجع عن العملية", detail=str(exc)[:500]), 400
