# Copyright (c) 2026 Mohammed Ayed Alharthi (محمد عايض الحارثي).
# All rights reserved for the author's original contributions to MOHA.
# Third-party libraries and components remain subject to their respective licenses.
# Authorship/ownership claims must match the actual human contributions and agreements.

"""Persistent meetings and document records with server-side authorization."""
import hashlib
import json
from datetime import datetime, timezone

from flask import jsonify, request, send_file
from flask_login import current_user, login_required
from io import BytesIO

from backend.tasks_api import Bad

ALLOWED_EXTENSIONS = {"pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "png", "jpg", "jpeg", "txt", "csv"}
MAX_FILE_SIZE = 20 * 1024 * 1024


def _dt(value):
    if not value:
        raise Bad("تاريخ ووقت الاجتماع مطلوبان")
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        raise Bad("تاريخ أو وقت غير صالح")


def register(app):
    from backend import app as m
    db = m.db

    def ext(row, prefix):
        return (row.ext_id or f"{prefix}{row.id}") if row else None

    def find(model, prefix, key):
        key = str(key or "")
        row = model.query.filter_by(ext_id=key).first()
        if not row and key.startswith(prefix) and key[len(prefix):].isdigit():
            row = db.session.get(model, int(key[len(prefix):]))
            if row and row.ext_id:
                row = None
        return row

    def body():
        value = request.get_json(silent=True)
        if not isinstance(value, dict):
            raise Bad("طلب غير صالح")
        return value

    def log(kind, row, action, changes):
        db.session.add(m.ActivityLog(actor_id=current_user.id, kind=kind, object_id=row.id,
            action=action, changes=json.dumps(changes, ensure_ascii=False, default=str)))

    def meeting_visible(row):
        if row.deleted_at:
            return False
        if current_user.role == "admin":
            return True
        if current_user.role == "manager":
            return row.department_id is not None and row.department_id == current_user.department_id
        participants = json.loads(row.participants or "[]")
        return row.organizer_id == current_user.id or current_user.id in participants or (
            row.department_id is not None and row.department_id == current_user.department_id)

    def meeting_editable(row=None):
        if current_user.role == "admin":
            return True
        if current_user.role == "manager" and current_user.department_id:
            return row is None or row.department_id == current_user.department_id
        return False

    def meeting_out(row):
        return {"id": ext(row, "mt"), "version": row.version, "title": row.title,
            "title_ar": row.title_ar or row.title, "title_en": row.title_en or row.title,
            "description": row.description or "", "starts_at": row.starts_at.isoformat(),
            "ends_at": row.ends_at.isoformat(), "category": row.category, "status": row.status,
            "location": row.location or "", "participants": [ext(db.session.get(m.User, int(i)), "u") for i in json.loads(row.participants or "[]")],
            "organizer_id": ext(row.organizer, "u"),
            "department_id": ext(db.session.get(m.Department, row.department_id), "d") if row.department_id else None,
            "project_id": ext(row.project, "p") if row.project else None}

    def doc_visible(row):
        if row.deleted_at:
            return False
        if current_user.role == "admin":
            return True
        if current_user.role == "manager":
            return row.department_id is not None and row.department_id == current_user.department_id
        task = db.session.get(m.Task, row.task_id) if row.task_id else None
        return row.owner_id == current_user.id or row.uploaded_by == current_user.id or (
            task is not None and (task.assignee_id == current_user.id or any(u.id == current_user.id for u in task.assignees)))

    def doc_out(row):
        return {"id": ext(row, "doc"), "version": row.version, "title": row.title,
            "title_ar": row.title_ar or row.title, "title_en": row.title_en or row.title,
            "category": row.category, "description": row.description or "",
            "owner_id": ext(row.owner, "u"), "uploaded_by": ext(row.uploader, "u"),
            "department_id": ext(db.session.get(m.Department, row.department_id), "d") if row.department_id else None,
            "project_id": ext(row.project, "p") if row.project else None,
            "task_id": ext(row.task, "t") if row.task else None,
            "original_name": row.original_name, "mime_type": row.mime_type,
            "size": row.size, "sha256": row.sha256, "has_file": row.blob is not None,
            "created_at": row.created_at.isoformat() if row.created_at else None}

    def validate_doc_links(owner_id, department_id, project_id, task_id):
        # Initialize both references: documents may be linked to only a task or only a project.
        project = None
        task = None
        owner = db.session.get(m.User, owner_id) if owner_id else current_user
        if not owner or not owner.active:
            raise Bad("مالك المستند غير صالح")
        if current_user.role == "manager" and department_id != current_user.department_id:
            raise Bad("المستند خارج إدارتك", 403)
        if project_id:
            project = find(m.Project, "p", project_id)
            if not project or project.deleted_at:
                raise Bad("المشروع غير موجود")
            if current_user.role == "manager" and project.department_id != current_user.department_id:
                raise Bad("المشروع خارج إدارتك", 403)
        if task_id:
            task = find(m.Task, "t", task_id)
            if not task or task.deleted_at:
                raise Bad("المهمة غير موجودة")
            if current_user.role == "employee" and task.assignee_id != current_user.id and not any(u.id == current_user.id for u in task.assignees):
                raise Bad("لا يمكنك إرفاق مستند بمهمة ليست ضمن مهامك", 403)
            if current_user.role == "manager" and task.department_id != current_user.department_id:
                raise Bad("المهمة خارج إدارتك", 403)
        if current_user.role == "employee" and task_id is None:
            raise Bad("يجب ربط مستند الموظف بمهمة يملك صلاحية الوصول إليها", 403)
        if current_user.role == "manager" and owner.department_id != current_user.department_id:
            raise Bad("مالك المستند خارج إدارتك", 403)
        if department_id and owner.department_id and department_id != owner.department_id:
            if current_user.role != "admin":
                raise Bad("الإدارة لا تطابق إدارة مالك المستند", 400)
        if task and project and task.project_id and task.project_id != project.id:
            raise Bad("المهمة لا تتبع المشروع المحدد")
        return owner

    def collaboration_snapshot():
        meetings = [meeting_out(x) for x in m.Meeting.query.order_by(m.Meeting.starts_at.asc()).all() if meeting_visible(x)]
        documents = [doc_out(x) for x in m.DocumentRecord.query.order_by(m.DocumentRecord.created_at.desc()).all() if doc_visible(x)]
        return {"meetings": meetings, "documents": documents}

    app.extensions["collaboration_snapshot"] = collaboration_snapshot

    @app.get("/api/meetings")
    @login_required
    def meetings_list():
        rows = m.Meeting.query.order_by(m.Meeting.starts_at.asc()).all()
        return jsonify(meetings=[meeting_out(x) for x in rows if meeting_visible(x)])

    @app.post("/api/meetings")
    @login_required
    def meetings_create():
        b = body()
        if not meeting_editable():
            raise Bad("إنشاء الاجتماعات للمدير أو مسؤول النظام", 403)
        title = str(b.get("title") or "").strip()
        start, end = _dt(b.get("starts_at")), _dt(b.get("ends_at"))
        if not title or end <= start:
            raise Bad("عنوان الاجتماع ووقت نهاية بعد البداية مطلوبان")
        department_key = b.get("department_id")
        department = find(m.Department, "d", department_key) if department_key else db.session.get(m.Department, current_user.department_id) if current_user.department_id else None
        department_id = department.id if department else None
        if department_key and not department:
            raise Bad("الإدارة غير موجودة")
        if current_user.role == "manager" and department_id != current_user.department_id:
            raise Bad("لا يمكنك إنشاء اجتماع خارج إدارتك", 403)
        project = find(m.Project, "p", b.get("project_id")) if b.get("project_id") else None
        if b.get("project_id") and not project:
            raise Bad("المشروع غير موجود")
        if project and current_user.role == "manager" and project.department_id != current_user.department_id:
            raise Bad("المشروع خارج إدارتك", 403)
        participants = b.get("participants", [])
        if not isinstance(participants, list) or len(participants) > 200:
            raise Bad("قائمة المشاركين غير صالحة")
        ids = []
        for key in participants:
            user = find(m.User, "u", key)
            if not user or not user.active:
                raise Bad("أحد المشاركين غير صالح")
            if current_user.role == "manager" and user.department_id != current_user.department_id:
                raise Bad("أحد المشاركين خارج إدارتك", 403)
            ids.append(user.id)
        row = m.Meeting(ext_id=str(b.get("id") or "")[:64] or None, title=title[:240],
            title_ar=str(b.get("title_ar") or title)[:240], title_en=str(b.get("title_en") or title)[:240],
            description=str(b.get("description") or "")[:10000], starts_at=start, ends_at=end,
            category=b.get("category") if b.get("category") in ("meet", "deadline", "reminder") else "meet",
            status=b.get("status") if b.get("status") in ("scheduled", "in_progress", "cancelled", "completed") else "scheduled",
            location=str(b.get("location") or "")[:500], participants=json.dumps(ids), organizer_id=current_user.id,
            department_id=department_id, project_id=project.id if project else None)
        if row.ext_id and m.Meeting.query.filter_by(ext_id=row.ext_id).first():
            raise Bad("الاجتماع موجود مسبقاً", 409)
        db.session.add(row); db.session.flush(); log("meetings", row, "created", {"title": title}); db.session.commit()
        return jsonify(meeting=meeting_out(row)), 201

    @app.get("/api/meetings/<key>")
    @login_required
    def meeting_read(key):
        row = find(m.Meeting, "mt", key)
        if not row or not meeting_visible(row):
            raise Bad("الاجتماع غير موجود أو خارج صلاحياتك", 404)
        return jsonify(meeting=meeting_out(row))

    @app.patch("/api/meetings/<key>")
    @login_required
    def meeting_update(key):
        row = find(m.Meeting, "mt", key)
        if not row or not meeting_visible(row):
            raise Bad("الاجتماع غير موجود أو خارج صلاحياتك", 404)
        if not meeting_editable(row):
            raise Bad("لا تملك صلاحية تعديل الاجتماع", 403)
        b = body()
        if b.pop("version", None) != row.version:
            raise Bad("عدّل مستخدم آخر الاجتماع", 409)
        allowed = {"title", "title_ar", "title_en", "description", "starts_at", "ends_at", "category", "status", "location", "participants", "project_id"}
        if set(b) - allowed:
            raise Bad("حقول غير مسموحة")
        for k, v in b.items():
            if k in ("title", "title_ar", "title_en"):
                v = str(v or "").strip()[:240]
                if not v: raise Bad("عنوان الاجتماع مطلوب")
            elif k in ("starts_at", "ends_at"):
                v = _dt(v)
            elif k == "description": v = str(v or "")[:10000]
            elif k == "location": v = str(v or "")[:500]
            elif k == "category":
                if v not in ("meet", "deadline", "reminder"): raise Bad("تصنيف غير صالح")
            elif k == "status":
                if v not in ("scheduled", "in_progress", "cancelled", "completed"): raise Bad("حالة غير صالحة")
            elif k == "participants":
                if not isinstance(v, list) or len(v) > 200: raise Bad("قائمة المشاركين غير صالحة")
                ids = []
                for key2 in v:
                    u = find(m.User, "u", key2)
                    if not u or not u.active: raise Bad("مشارك غير صالح")
                    if current_user.role == "manager" and u.department_id != current_user.department_id: raise Bad("مشارك خارج إدارتك", 403)
                    ids.append(u.id)
                v = json.dumps(ids)
            elif k == "project_id":
                project = find(m.Project, "p", v) if v else None
                if v and not project: raise Bad("المشروع غير موجود")
                if project and current_user.role == "manager" and project.department_id != current_user.department_id: raise Bad("المشروع خارج إدارتك", 403)
                v = project.id if project else None
            setattr(row, k, v)
        if row.ends_at <= row.starts_at: raise Bad("وقت نهاية الاجتماع يجب أن يكون بعد البداية")
        log("meetings", row, "updated", b); db.session.commit()
        return jsonify(meeting=meeting_out(row))

    @app.delete("/api/meetings/<key>")
    @login_required
    def meeting_delete(key):
        row = find(m.Meeting, "mt", key)
        if not row or not meeting_visible(row): raise Bad("الاجتماع غير موجود أو خارج صلاحياتك", 404)
        if not meeting_editable(row): raise Bad("لا تملك صلاحية إلغاء الاجتماع", 403)
        if request.args.get("version") not in (None, str(row.version)): raise Bad("عدّل مستخدم آخر الاجتماع", 409)
        row.deleted_at = datetime.now(timezone.utc); row.status = "cancelled"
        log("meetings", row, "deleted", {"title": row.title}); db.session.commit()
        return jsonify(ok=True)

    @app.get("/api/documents")
    @login_required
    def documents_list():
        rows = m.DocumentRecord.query.order_by(m.DocumentRecord.created_at.desc()).all()
        return jsonify(documents=[doc_out(x) for x in rows if doc_visible(x)])

    @app.post("/api/documents")
    @login_required
    def documents_create():
        upload = request.files.get("file")
        b = request.form.to_dict() if request.content_type and request.content_type.startswith("multipart/") else body()
        title = str(b.get("title") or "").strip()
        if not title: raise Bad("عنوان المستند مطلوب")
        owner = find(m.User, "u", b.get("owner_id")) if b.get("owner_id") else current_user
        if not owner: raise Bad("مالك المستند غير موجود")
        project_key, task_key = b.get("project_id"), b.get("task_id")
        project = find(m.Project, "p", project_key) if project_key else None
        task = find(m.Task, "t", task_key) if task_key else None
        if project_key and not project: raise Bad("المشروع غير موجود")
        if task_key and not task: raise Bad("المهمة غير موجودة")
        department = find(m.Department, "d", b.get("department_id")) if b.get("department_id") else None
        if b.get("department_id") and not department:
            raise Bad("الإدارة غير موجودة")
        department_id = department.id if department else (task.department_id if task else owner.department_id)
        validate_doc_links(owner.id, department_id, project_key, task_key)
        if current_user.role == "employee" and owner.id != current_user.id:
            raise Bad("لا يمكنك رفع مستند باسم مستخدم آخر", 403)
        blob, filename, mime, size, digest = None, None, None, 0, None
        if upload and upload.filename:
            original = upload.filename.replace("\\", "/").split("/")[-1].strip()
            if "." not in original: raise Bad("امتداد الملف غير مسموح")
            extn = original.rsplit(".", 1)[1].lower()
            if extn not in ALLOWED_EXTENSIONS: raise Bad("نوع الملف غير مسموح")
            blob = upload.read(MAX_FILE_SIZE + 1)
            if len(blob) > MAX_FILE_SIZE: raise Bad("حجم الملف يتجاوز 20MB")
            if not blob: raise Bad("الملف فارغ")
            signatures = {
                "pdf": blob.startswith(b"%PDF-"), "png": blob.startswith(b"\x89PNG\r\n\x1a\n"),
                "jpg": blob.startswith(b"\xff\xd8\xff"), "jpeg": blob.startswith(b"\xff\xd8\xff"),
                "docx": blob.startswith(b"PK\x03\x04"), "xlsx": blob.startswith(b"PK\x03\x04"),
                "pptx": blob.startswith(b"PK\x03\x04"),
                "doc": blob.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"),
                "xls": blob.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"),
                "ppt": blob.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")}
            if extn in signatures and not signatures[extn]: raise Bad("محتوى الملف لا يطابق امتداده")
            if extn in ("txt", "csv") and (b"\x00" in blob or len(blob) > 0 and b"<script" in blob[:4096].lower()):
                raise Bad("محتوى الملف النصي غير صالح")
            size, digest, filename = len(blob), hashlib.sha256(blob).hexdigest(), original[:255]
            mime = upload.mimetype or "application/octet-stream"
        elif request.content_type and request.content_type.startswith("multipart/"):
            raise Bad("اختر ملفاً صالحاً")
        row = m.DocumentRecord(ext_id=str(b.get("id") or "")[:64] or None,
            title=title[:240], title_ar=str(b.get("title_ar") or title)[:240], title_en=str(b.get("title_en") or title)[:240],
            category=b.get("category") if b.get("category") in ("policy", "proc", "guide", "res", "faq") else "guide",
            description=str(b.get("description") or "")[:10000], owner_id=owner.id, uploaded_by=current_user.id,
            department_id=department_id, project_id=project.id if project else None, task_id=task.id if task else None,
            original_name=filename, mime_type=mime, size=size, sha256=digest, blob=blob)
        if row.ext_id and m.DocumentRecord.query.filter_by(ext_id=row.ext_id).first(): raise Bad("المستند موجود مسبقاً", 409)
        db.session.add(row); db.session.flush(); log("documents", row, "uploaded" if blob else "created", {"title": title, "size": size}); db.session.commit()
        return jsonify(document=doc_out(row)), 201

    @app.get("/api/documents/<key>")
    @login_required
    def document_read(key):
        row = find(m.DocumentRecord, "doc", key)
        if not row or not doc_visible(row): raise Bad("المستند غير موجود أو خارج صلاحياتك", 404)
        return jsonify(document=doc_out(row))

    @app.patch("/api/documents/<key>")
    @login_required
    def document_update(key):
        row = find(m.DocumentRecord, "doc", key)
        if not row or not doc_visible(row): raise Bad("المستند غير موجود أو خارج صلاحياتك", 404)
        if current_user.role != "admin" and not (current_user.role == "manager" and row.department_id == current_user.department_id):
            raise Bad("لا تملك صلاحية تعديل المستند", 403)
        b = body()
        if b.pop("version", None) != row.version: raise Bad("عدّل مستخدم آخر المستند", 409)
        allowed = {"title", "title_ar", "title_en", "category", "description", "owner_id", "project_id", "task_id"}
        if set(b) - allowed: raise Bad("حقول غير مسموحة")
        for k, v in b.items():
            if k in ("title", "title_ar", "title_en"):
                v = str(v or "").strip()[:240]
                if not v: raise Bad("عنوان المستند مطلوب")
            elif k == "category":
                if v not in ("policy", "proc", "guide", "res", "faq"): raise Bad("تصنيف غير صالح")
            elif k == "description": v = str(v or "")[:10000]
            elif k == "owner_id":
                u = find(m.User, "u", v)
                if not u: raise Bad("المالك غير موجود")
                v = u.id
            elif k == "project_id":
                p = find(m.Project, "p", v) if v else None
                if v and not p: raise Bad("المشروع غير موجود")
                v = p.id if p else None
            elif k == "task_id":
                t = find(m.Task, "t", v) if v else None
                if v and not t: raise Bad("المهمة غير موجودة")
                v = t.id if t else None
            setattr(row, k, v)
        project_row = db.session.get(m.Project, row.project_id) if row.project_id else None
        task_row = db.session.get(m.Task, row.task_id) if row.task_id else None
        validate_doc_links(row.owner_id, row.department_id, ext(project_row, "p"), ext(task_row, "t"))
        log("documents", row, "updated", b); db.session.commit()
        return jsonify(document=doc_out(row))

    @app.get("/api/documents/<key>/download")
    @login_required
    def document_download(key):
        row = find(m.DocumentRecord, "doc", key)
        if not row or not doc_visible(row): raise Bad("المستند غير موجود أو خارج صلاحياتك", 404)
        if row.blob is None: raise Bad("لا يوجد ملف مرفق بهذا السجل", 404)
        response = send_file(BytesIO(row.blob), mimetype=row.mime_type or "application/octet-stream",
            as_attachment=True, download_name=row.original_name or "document", max_age=0)
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.delete("/api/documents/<key>")
    @login_required
    def document_delete(key):
        row = find(m.DocumentRecord, "doc", key)
        if not row or not doc_visible(row): raise Bad("المستند غير موجود أو خارج صلاحياتك", 404)
        if current_user.role != "admin" and not (current_user.role == "manager" and row.department_id == current_user.department_id):
            raise Bad("لا تملك صلاحية حذف المستند", 403)
        if request.args.get("version") not in (None, str(row.version)): raise Bad("عدّل مستخدم آخر المستند", 409)
        row.deleted_at = datetime.now(timezone.utc)
        log("documents", row, "deleted", {"title": row.title}); db.session.commit()
        return jsonify(ok=True)

    @app.post("/api/collaboration/migration")
    @login_required
    def collaboration_migration():
        if current_user.role != "admin":
            raise Bad("ترحيل بيانات الاجتماعات والمستندات لمسؤول النظام فقط", 403)
        b = body()
        meetings_in = b.get("meetings", [])
        documents_in = b.get("documents", [])
        if not isinstance(meetings_in, list) or not isinstance(documents_in, list):
            raise Bad("بيانات الترحيل غير صالحة")
        if len(meetings_in) > 1000 or len(documents_in) > 1000:
            raise Bad("عدد السجلات يتجاوز الحد المسموح")
        create_meetings, create_documents, conflicts, skipped = [], [], [], []
        for item in meetings_in:
            if not isinstance(item, dict):
                skipped.append("meeting:invalid"); continue
            key = str(item.get("id") or "")[:64]
            if not key or not str(item.get("title") or "").strip():
                skipped.append(key or "meeting:missing-id"); continue
            if m.Meeting.query.filter_by(ext_id=key).first():
                conflicts.append("meeting:" + key); continue
            try:
                start, end = _dt(item.get("starts_at")), _dt(item.get("ends_at"))
                if end <= start: raise ValueError()
            except Exception:
                skipped.append("meeting:" + key + ":invalid-time"); continue
            create_meetings.append((key, item, start, end))
        for item in documents_in:
            if not isinstance(item, dict):
                skipped.append("document:invalid"); continue
            key = str(item.get("id") or "")[:64]
            if not key or not str(item.get("title") or "").strip():
                skipped.append(key or "document:missing-id"); continue
            if m.DocumentRecord.query.filter_by(ext_id=key).first():
                conflicts.append("document:" + key); continue
            owner = find(m.User, "u", item.get("owner_id")) if item.get("owner_id") else current_user
            project = find(m.Project, "p", item.get("project_id")) if item.get("project_id") else None
            task = find(m.Task, "t", item.get("task_id")) if item.get("task_id") else None
            if not owner or (item.get("project_id") and not project) or (item.get("task_id") and not task):
                skipped.append("document:" + key + ":invalid-reference"); continue
            create_documents.append((key, item, owner, project, task))
        preview = {"meetings_to_create": len(create_meetings), "documents_to_create": len(create_documents),
                   "conflicts": conflicts, "skipped": skipped,
                   "note": "ترحيل بيانات وصفية فقط؛ الملفات الثنائية القديمة لا تُستورد."}
        if b.get("dry_run"):
            return jsonify(preview)
        for key, item, start, end in create_meetings:
            department = find(m.Department, "d", item.get("department_id")) if item.get("department_id") else None
            project = find(m.Project, "p", item.get("project_id")) if item.get("project_id") else None
            if item.get("department_id") and not department: raise Bad("إدارة اجتماع غير موجودة: " + key)
            if item.get("project_id") and not project: raise Bad("مشروع اجتماع غير موجود: " + key)
            participant_ids = []
            for pid in item.get("participants", []):
                user = find(m.User, "u", pid)
                if not user or not user.active: raise Bad("مشارك اجتماع غير صالح: " + key)
                participant_ids.append(user.id)
            row = m.Meeting(ext_id=key, title=str(item["title"]).strip()[:240],
                title_ar=str(item.get("title_ar") or item["title"])[:240], title_en=str(item.get("title_en") or item["title"])[:240],
                description=str(item.get("description") or "")[:10000], starts_at=start, ends_at=end,
                category=item.get("category") if item.get("category") in ("meet", "deadline", "reminder") else "meet",
                status=item.get("status") if item.get("status") in ("scheduled", "in_progress", "cancelled", "completed") else "scheduled",
                location=str(item.get("location") or "")[:500], participants=json.dumps(participant_ids),
                organizer_id=current_user.id, department_id=department.id if department else None,
                project_id=project.id if project else None)
            db.session.add(row); db.session.flush(); log("meetings", row, "migrated", {"title": row.title})
        for key, item, owner, project, task in create_documents:
            department = find(m.Department, "d", item.get("department_id")) if item.get("department_id") else None
            department_id = department.id if department else (task.department_id if task else owner.department_id)
            validate_doc_links(owner.id, department_id, item.get("project_id"), item.get("task_id"))
            row = m.DocumentRecord(ext_id=key, title=str(item["title"]).strip()[:240],
                title_ar=str(item.get("title_ar") or item["title"])[:240], title_en=str(item.get("title_en") or item["title"])[:240],
                category=item.get("category") if item.get("category") in ("policy", "proc", "guide", "res", "faq") else "guide",
                description=str(item.get("description") or "")[:10000], owner_id=owner.id, uploaded_by=current_user.id,
                department_id=department_id, project_id=project.id if project else None, task_id=task.id if task else None)
            db.session.add(row); db.session.flush(); log("documents", row, "migrated_metadata", {"title": row.title})
        db.session.commit()
        return jsonify(ok=True, **preview)
