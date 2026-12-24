# Copyright (c) 2026 Mohammed Ayed Alharthi (محمد عايض الحارثي).
# All rights reserved for the author's original contributions to MOHA.
# Third-party libraries and components remain subject to their respective licenses.
# Authorship/ownership claims must match the actual human contributions and agreements.

"""Ordered multi-employee task hand-off workflow."""
from datetime import datetime, timezone
import json
from flask import jsonify, request
from flask_login import current_user, login_required
from backend.tasks_api import Bad


def register(app):
    from backend import app as m
    db = m.db

    def now():
        return datetime.now(timezone.utc)

    def find_user(key):
        key = str(key or "")
        u = m.User.query.filter_by(ext_id=key, active=True).first()
        if not u and key.startswith("u") and key[1:].isdigit():
            u = db.session.get(m.User, int(key[1:]))
            if u and (u.ext_id or f"u{u.id}") != key: u = None
        return u

    def find_task(key):
        t = m.Task.query.filter_by(ext_id=key, deleted_at=None).first()
        if not t and str(key).startswith("t") and str(key)[1:].isdigit():
            t = db.session.get(m.Task, int(str(key)[1:]))
            if t and (t.ext_id or f"t{t.id}") != key: t = None
        if not t: raise Bad("المعاملة غير موجودة", 404)
        if current_user.role == "manager" and t.department_id != current_user.department_id:
            raise Bad("المعاملة خارج إدارتك", 403)
        if current_user.role == "employee" and t.assignee_id != current_user.id and not any(x.id == current_user.id for x in t.assignees):
            raise Bad("المعاملة ليست ضمن مهامك", 403)
        return t

    def rows(t):
        return m.TaskStage.query.filter_by(task_id=t.id).order_by(m.TaskStage.seq).all()

    def snapshot(t):
        stages = rows(t)
        total = round(sum(x.progress for x in stages) / len(stages)) if stages else t.progress
        return {"task_id": t.ext_id or f"t{t.id}", "progress": total, "stages": [
            {"id": x.id, "seq": x.seq, "employee_id": x.user.ext_id or f"u{x.user_id}",
             "employee": x.user.name, "title": x.title, "due_date": x.due_date,
             "progress": x.progress, "status": x.status, "note": x.note,
             "received_at": x.received_at.isoformat() if x.received_at else None,
             "forwarded_at": x.forwarded_at.isoformat() if x.forwarded_at else None,
             "completed_at": x.completed_at.isoformat() if x.completed_at else None}
            for x in stages]}

    def update_total(t):
        stages = rows(t)
        if stages:
            t.progress = round(sum(x.progress for x in stages) / len(stages))
            if any(x.status == "active" for x in stages): t.status = "in_progress"
            elif all(x.status == "completed" for x in stages): t.status = "review"
            else: t.status = "new"

    @app.get("/api/tasks/<key>/workflow")
    @login_required
    def workflow_read(key):
        return jsonify(workflow=snapshot(find_task(key)))

    @app.put("/api/tasks/<key>/workflow")
    @login_required
    def workflow_configure(key):
        t = find_task(key)
        if current_user.role not in ("admin", "manager"):
            raise Bad("إعداد مراحل المعاملة للمدير فقط", 403)
        b = request.get_json(silent=True) or {}
        stages = b.get("stages")
        if not isinstance(stages, list) or not 1 <= len(stages) <= 50:
            raise Bad("حدد مرحلة واحدة على الأقل وبحد أقصى 50 مرحلة")
        existing = rows(t)
        if any(x.status != "waiting" for x in existing):
            raise Bad("لا يمكن استبدال مراحل بدأت بالفعل")
        parsed, seen = [], set()
        for i, item in enumerate(stages):
            if not isinstance(item, dict): raise Bad("بيانات مرحلة غير صالحة")
            u = find_user(item.get("employee_id"))
            if not u: raise Bad("تعذر العثور على أحد حسابات الموظفين النشطة")
            if u.id in seen: raise Bad("لا تكرر الموظف في أكثر من مرحلة")
            if current_user.role == "manager" and u.department_id != current_user.department_id:
                raise Bad("الموظف خارج إدارتك", 403)
            title = str(item.get("title") or "").strip()[:240] or f"المرحلة {i+1}"
            due = str(item.get("due_date") or "")[:80]
            parsed.append((u, title, due))
            seen.add(u.id)
        for x in existing: db.session.delete(x)
        db.session.flush()
        for i, (u, title, due) in enumerate(parsed):
            active = i == 0
            db.session.add(m.TaskStage(task_id=t.id, seq=i+1, user_id=u.id, title=title,
                due_date=due, status="active" if active else "waiting",
                received_at=now() if active else None))
            db.session.add(m.Notification(user_id=u.id, text=f"أُسندت إليك مرحلة في المعاملة: {t.title}" if active else f"أُضيفت إلى سير معاملة: {t.title}"))
        t.assignee = parsed[0][0]
        t.assignees = [x[0] for x in parsed[1:]]
        t.department_id = parsed[0][0].department_id
        t.progress = 0; t.status = "in_progress"
        db.session.add(m.AuditLog(actor_id=current_user.id, task_id=t.id, action="workflow_configured",
            old_values="{}", new_values=json.dumps(snapshot(t), ensure_ascii=False)))
        db.session.commit()
        return jsonify(workflow=snapshot(t))

    @app.patch("/api/tasks/<key>/workflow/stages/<int:stage_id>")
    @login_required
    def workflow_update_stage(key, stage_id):
        t = find_task(key)
        stage = db.session.get(m.TaskStage, stage_id)
        if not stage or stage.task_id != t.id: raise Bad("المرحلة غير موجودة", 404)
        if current_user.role != "admin" and stage.user_id != current_user.id:
            raise Bad("يمكنك تحديث مرحلتك المسندة إليك فقط", 403)
        if stage.status != "active": raise Bad("هذه المرحلة ليست نشطة حالياً", 409)
        b = request.get_json(silent=True) or {}
        if set(b) - {"progress", "note"}: raise Bad("حقول غير مسموحة")
        if "progress" in b:
            v = b["progress"]
            if not isinstance(v, int) or not 0 <= v <= 100: raise Bad("النسبة يجب أن تكون بين 0 و100")
            stage.progress = v
        if "note" in b: stage.note = str(b["note"] or "")[:2000]
        update_total(t)
        db.session.add(m.AuditLog(actor_id=current_user.id, task_id=t.id, action="stage_progress",
            old_values="{}", new_values=str({"stage": stage.id, "progress": stage.progress, "note": stage.note})))
        db.session.commit()
        return jsonify(workflow=snapshot(t))

    @app.post("/api/tasks/<key>/workflow/stages/<int:stage_id>/forward")
    @login_required
    def workflow_forward(key, stage_id):
        t = find_task(key)
        stage = db.session.get(m.TaskStage, stage_id)
        if not stage or stage.task_id != t.id: raise Bad("المرحلة غير موجودة", 404)
        if current_user.role != "admin" and stage.user_id != current_user.id:
            raise Bad("التحويل متاح للموظف المكلف بالمرحلة فقط", 403)
        if stage.status != "active": raise Bad("المرحلة ليست نشطة", 409)
        b = request.get_json(silent=True) or {}
        if b.get("note") is not None: stage.note = str(b["note"])[:2000]
        if stage.progress < 100: raise Bad("أكمل المرحلة إلى 100% قبل التحويل")
        stage.status = "completed"; stage.completed_at = now(); stage.forwarded_at = now()
        nxt = m.TaskStage.query.filter(m.TaskStage.task_id == t.id, m.TaskStage.seq > stage.seq).order_by(m.TaskStage.seq).first()
        if nxt:
            nxt.status = "active"; nxt.received_at = now()
            db.session.add(m.Notification(user_id=nxt.user_id, text=f"وصلتك المعاملة من {current_user.name}: {t.title}"))
        update_total(t)
        db.session.add(m.AuditLog(actor_id=current_user.id, task_id=t.id, action="stage_forwarded",
            old_values="{}", new_values=str({"stage": stage.id, "next_stage": nxt.id if nxt else None})))
        if not nxt:
            for manager in m.User.query.filter_by(role="manager", department_id=t.department_id, active=True):
                db.session.add(m.Notification(user_id=manager.id, text=f"اكتملت جميع مراحل المعاملة وتحتاج اعتمادك: {t.title}"))
        db.session.commit()
        return jsonify(workflow=snapshot(t), completed=not bool(nxt))
