# Copyright (c) 2026 Mohammed Ayed Alharthi (محمد عايض الحارثي).
# All rights reserved for the author's original contributions to MOHA.
# Third-party libraries and components remain subject to their respective licenses.
# Authorship/ownership claims must match the actual human contributions and agreements.

"""Task REST API and browser-data migration. All authorization happens here."""
import json
from datetime import date, datetime, timezone
from flask import jsonify, request
from flask_login import current_user, login_required
from sqlalchemy import inspect, text
from sqlalchemy.orm.exc import StaleDataError

STATUS = {"new": "new", "prog": "in_progress", "rev": "review", "done": "done", "late": "late"}
UI = {v: k for k, v in STATUS.items()}
FIELDS = {"title", "title_en", "description", "project_id", "assignee_id", "priority", "status",
          "progress", "due_date", "start_date", "milestone_id", "depends_on", "assignee_ids"}


class Bad(Exception):
    def __init__(self, msg, code=400): self.msg, self.code = msg, code


def ensure_schema(db):
    """Add new nullable columns to databases created by earlier stages."""
    for table in db.metadata.sorted_tables:
        have = {c["name"] for c in inspect(db.engine).get_columns(table.name)}
        for col in table.columns:
            if col.name not in have:
                kind = col.type.compile(db.engine.dialect)
                extra = " DEFAULT 1 NOT NULL" if col.name == "version" else ""
                with db.engine.begin() as c:
                    c.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN {col.name} {kind}{extra}'))


def register(app):
    from backend import app as m
    db = m.db

    def ext(row, p): return (row.ext_id or f"{p}{row.id}") if row else None

    def find(model, p, key):
        key = str(key or "")
        row = model.query.filter_by(ext_id=key).first()
        if not row and key.startswith(p) and key[len(p):].isdigit():
            row = db.session.get(model, int(key[len(p):]))
            row = row if row and not row.ext_id else None
        return row

    def manager(): return current_user.role in ("admin", "manager")

    def out(t):
        return {"id": ext(t, "t"), "version": t.version, "title": t.title, "title_en": t.title_en or t.title,
                "description": t.description or "", "project_id": ext(t.project, "p"),
                "assignee_id": ext(t.assignee, "u"), "assignee_ids": list(dict.fromkeys([ext(t.assignee, "u")] + [ext(u, "u") for u in t.assignees if u.id != t.assignee_id])), "priority": t.priority or "mid",
                "status": UI.get(t.status, "new"), "progress": t.progress,
                "due_date": t.due_date and t.due_date.isoformat(),
                "start_date": t.start_date and t.start_date.isoformat(),
                "milestone_id": t.milestone_id or "", "depends_on": t.depends_on or "",
                "comments": json.loads(t.comments or "[]")}

    def audit(t, action, old, new):
        db.session.add(m.AuditLog(actor_id=current_user.id, task_id=t.id, action=action,
            old_values=json.dumps(old, ensure_ascii=False), new_values=json.dumps(new, ensure_ascii=False)))

    def apply(t, data):
        if set(data) - FIELDS: raise Bad("حقول غير مسموحة")
        for k, v in data.items():
            if k in ("title", "title_en"):
                v = str(v or "").strip()[:240]
                if not v: raise Bad("العنوان مطلوب")
            elif k == "description": v = str(v or "")[:5000]
            elif k == "progress":
                if not isinstance(v, int) or not 0 <= v <= 100: raise Bad("نسبة غير صالحة")
            elif k == "priority":
                if v not in ("high", "mid", "low"): raise Bad("أولوية غير صالحة")
            elif k == "status":
                if v not in STATUS: raise Bad("حالة غير صالحة")
                v = STATUS[v]
            elif k in ("due_date", "start_date"):
                try: v = date.fromisoformat(v) if v else None
                except (TypeError, ValueError): raise Bad("تاريخ غير صالح")
            elif k in ("milestone_id", "depends_on"): v = str(v or "")[:64]
            elif k == "project_id":
                row = find(m.Project, "p", v) if v else None
                if (v and not row) or (row and row.deleted_at): raise Bad("المشروع غير موجود")
                t.project = row; continue
            elif k == "assignee_id":
                u = find(m.User, "u", v)
                if not u or not u.active: raise Bad("المسؤول غير موجود")
                if current_user.role == "manager" and u.department_id != current_user.department_id:
                    raise Bad("المسؤول خارج إدارتك", 403)
                t.assignee, t.department_id = u, u.department_id; continue
            elif k == "assignee_ids":
                if not isinstance(v, list) or not v: raise Bad("يجب تحديد موظف واحد على الأقل")
                people = []
                for key in v:
                    u = find(m.User, "u", key)
                    if not u or not u.active: raise Bad("أحد الموظفين المحددين غير موجود أو غير نشط")
                    if current_user.role == "manager" and u.department_id != current_user.department_id:
                        raise Bad("لا يمكن إسناد المعاملة لموظف خارج إدارتك", 403)
                    if u.id not in {x.id for x in people}: people.append(u)
                primary = t.assignee if t.assignee and t.assignee.id in {x.id for x in people} else people[0]
                t.assignee = primary
                t.department_id = primary.department_id
                t.assignees = [u for u in people if u.id != primary.id]
                continue
            setattr(t, k, v)

    def check_links(t):
        if t.milestone_id:
            stone = m.Milestone.query.filter_by(ext_id=t.milestone_id, deleted_at=None).first()
            if not stone and t.milestone_id[1:].isdigit(): stone = db.session.get(m.Milestone, int(t.milestone_id[1:]))
            if not stone or stone.deleted_at or not t.project or stone.project_id != t.project.id:
                raise Bad("المرحلة غير موجودة في مشروع المهمة")
        seen, key = {ext(t, "t")}, t.depends_on
        while key:
            if key in seen: raise Bad("اعتماد دائري بين المهام")
            seen.add(key); other = find(m.Task, "t", key)
            if not other or other.deleted_at: raise Bad("المهمة المعتمد عليها غير موجودة")
            key = other.depends_on

    def get_task(key):
        t = find(m.Task, "t", key)
        if not t or t.deleted_at or (current_user.role == "manager" and (t.department_id is None or
                t.department_id != current_user.department_id)) or (
                current_user.role == "employee" and t.assignee_id != current_user.id and not any(u.id == current_user.id for u in t.assignees)):
            raise Bad("المهمة غير موجودة أو خارج صلاحياتك", 404)
        return t

    def visible():
        q = m.Task.query.filter(m.Task.deleted_at.is_(None))
        if current_user.role == "manager":
            return q.filter(m.Task.department_id == current_user.department_id, m.Task.department_id.isnot(None))
        return q if current_user.role == "admin" else q.filter(db.or_(m.Task.assignee_id == current_user.id, m.Task.assignees.any(m.User.id == current_user.id)))

    def body(): 
        b = request.get_json(silent=True)
        if not isinstance(b, dict): raise Bad("طلب غير صالح")
        return b

    @app.errorhandler(Bad)
    def bad(e):
        db.session.rollback(); return jsonify(error=e.msg), e.code

    @app.errorhandler(StaleDataError)
    def stale(e):
        db.session.rollback(); return jsonify(error="عدّل مستخدم آخر المهمة"), 409

    @app.get("/api/bootstrap")
    @login_required
    def bootstrap():
        return jsonify(
            migrated=bool(m.MigrationBackup.query.first() or m.Task.query.first()),
            me=ext(current_user, "u"), role=current_user.role,
            tasks=[out(t) for t in visible().order_by(m.Task.id.desc())],
            **app.extensions["org_snapshot"](),
            **app.extensions.get("collaboration_snapshot", lambda: {})())

    @app.post("/api/tasks")
    @login_required
    def create_task():
        if not manager(): raise Bad("الإنشاء للمدير فقط", 403)
        b = body(); key = str(b.pop("id", "") or "")[:64] or None
        if key and m.Task.query.filter_by(ext_id=key).first(): raise Bad("المهمة موجودة", 409)
        if not b.get("title") or not (b.get("assignee_id") or b.get("assignee_ids")): raise Bad("العنوان والمسؤول مطلوبان")
        t = m.Task(ext_id=key)
        with db.session.no_autoflush: apply(t, b); check_links(t)
        db.session.add(t); db.session.flush()
        audit(t, "task_created", {}, out(t)); db.session.commit()
        return jsonify(task=out(t)), 201

    @app.get("/api/tasks/<key>")
    @login_required
    def read_task(key): return jsonify(task=out(get_task(key)))

    @app.patch("/api/tasks/<key>")
    @login_required
    def update_task(key):
        t = get_task(key); b = body(); version = b.pop("version", None)
        if version != t.version: raise Bad("عدّل مستخدم آخر المهمة", 409)
        old, pending = out(t), False
        if not manager():
            if set(b) - {"status", "progress"}: raise Bad("يمكنك تعديل الحالة والإنجاز فقط", 403)
            if t.status == "done": raise Bad("المهمة مغلقة", 403)
            if b.get("status") == "done" or b.get("progress") == 100:
                pending = True; b = {"status": "rev"}
                if not m.Approval.query.filter_by(task_id=t.id, status="pending").first():
                    db.session.add(m.Approval(task_id=t.id, requested_by=current_user.id))
        assignee = (t.assignee_id, tuple(sorted(u.id for u in t.assignees)))
        with db.session.no_autoflush:
            apply(t, b)
            if {"depends_on", "milestone_id", "project_id"} & set(b): check_links(t)
        if assignee != (t.assignee_id, tuple(sorted(u.id for u in t.assignees))):
            m.Approval.query.filter_by(task_id=t.id, status="pending").update({"status": "cancelled"})
        audit(t, "completion_requested" if pending else "task_updated",
              {k: old[k] for k in b}, {k: out(t)[k] for k in b})
        db.session.commit()
        return jsonify(task=out(t), pending_approval=pending)

    @app.delete("/api/tasks/<key>")
    @login_required
    def delete_task(key):
        t = get_task(key)
        if not manager(): raise Bad("الحذف للمدير فقط", 403)
        v = request.args.get("version")
        if v and v != str(t.version): raise Bad("عدّل مستخدم آخر المهمة", 409)
        audit(t, "task_deleted", out(t), {})
        t.deleted_at = datetime.now(timezone.utc); db.session.commit()
        return jsonify(ok=True)

    @app.put("/api/tasks/<key>/comments")
    @login_required
    def put_comments(key):
        t = get_task(key); b = body(); incoming = b.get("comments")
        if "version" in b and b["version"] != t.version: raise Bad("عدّل مستخدم آخر المهمة", 409)
        if not isinstance(incoming, list) or len(incoming) > 500: raise Bad("تعليقات غير صالحة")
        old = {c["id"]: c for c in json.loads(t.comments or "[]")}
        me, result = ext(current_user, "u"), []
        for c in incoming:
            if not isinstance(c, dict) or not c.get("id"): raise Bad("تعليق غير صالح")
            was = old.pop(c["id"], None)
            if was and was.get("authorId") != me and not manager(): result.append(was); continue
            new = dict(was or {"id": str(c["id"])[:64], "authorId": me, "parentId": c.get("parentId"),
                               "ts": int(datetime.now(timezone.utc).timestamp() * 1000)})
            new["t"] = str(c.get("t", ""))[:2000]
            for flag in ("gone", "edited"):
                if c.get(flag): new[flag] = True
            result.append(new)
        if not manager(): result += [c for c in old.values() if c.get("authorId") != me]
        audit(t, "comments_changed", {"comments": json.loads(t.comments or "[]")}, {"comments": result})
        t.comments = json.dumps(result, ensure_ascii=False); db.session.commit()
        return jsonify(task=out(t))

    @app.post("/api/migration")
    @login_required
    def migrate():
        if current_user.role != "admin": raise Bad("الترحيل لمسؤول النظام فقط", 403)
        b = body()
        try:
            users = {}
            for p in b["people"]:
                u = m.User.query.filter_by(email=str(p.get("email", "")).strip().lower(), active=True).first()
                if u: users[p["id"]] = (u, p)
            missing = sorted({str(k) for t in b["tasks"] for k in (t.get("assignee_ids") or [t.get("assignee_id")]) if k not in users})
            if missing:
                names = [p.get("email") or p["id"] for p in b["people"] if p["id"] in missing]
                return jsonify(error="أنشئ حسابات لهذه العناوين أولاً", unmatched=names or missing), 409
            done_before = m.MigrationBackup.query.first()
            if done_before and any(not m.Task.query.filter_by(ext_id=t["id"]).first() for t in b["tasks"]):
                raise Bad("تم الترحيل مسبقاً", 409)
            if b.get("dry_run"): return jsonify(ready=True, count=len(b["tasks"]))
            if not done_before:
                db.session.add(m.MigrationBackup(id=1, user_id=current_user.id, payload=json.dumps(b, ensure_ascii=False)))
            for model, p, rows in ((m.Department, "d", b["departments"]), (m.Project, "p", b["projects"])):
                for r in rows:
                    row = find(model, p, r["id"]) or model.query.filter_by(name=r["name"]).first()
                    if not row: row = model(name=r["name"]); db.session.add(row)
                    row.ext_id = row.ext_id or r["id"]; db.session.flush()
            for key, (u, p) in users.items():
                u.ext_id = u.ext_id or key
                dep = find(m.Department, "d", p.get("department_id"))
                if dep and not u.department_id: u.department_id = dep.id
            db.session.flush()
            for src in b["tasks"]:
                if m.Task.query.filter_by(ext_id=src["id"]).first(): continue
                t = m.Task(ext_id=src["id"], comments=json.dumps(src.get("comments") or [], ensure_ascii=False))
                data = {k: src[k] for k in FIELDS if k in src}
                primary_key = src.get("assignee_id") or (src.get("assignee_ids") or [None])[0]
                data["assignee_id"] = ext(users[primary_key][0], "u")
                if src.get("assignee_ids"): data["assignee_ids"] = [ext(users[k][0], "u") for k in src["assignee_ids"]]
                with db.session.no_autoflush: apply(t, data)
                db.session.add(t); db.session.flush()
                audit(t, "task_migrated", {}, out(t))
            db.session.commit()
        except (KeyError, TypeError):
            raise Bad("بيانات الترحيل غير مكتملة")
        return jsonify(ids=[r["id"] for r in b["tasks"]])

    def approver():
        if not manager(): raise Bad("هذه العملية تتطلب صلاحية المدير", 403)

    @app.get("/api/approvals")
    @login_required
    def approvals_list():
        approver()
        ids = {t.id for t in visible()}
        rows = m.Approval.query.filter_by(status="pending").order_by(m.Approval.created_at)
        return jsonify(approvals=[{"id": a.id, "task": a.task.title, "employee": a.requester.name,
            "progress": a.task.progress, "submitted": a.created_at.isoformat(), "note": a.note,
            "own": a.requested_by == current_user.id,
            "history": [{"at": h.created_at.isoformat(), "actor": h.actor.name, "action": h.action}
                for h in m.AuditLog.query.filter_by(task_id=a.task_id).order_by(m.AuditLog.id.desc()).limit(20)]}
            for a in rows if a.task_id in ids])

    @app.post("/api/approvals/<int:approval_id>/decision")
    @login_required
    def decide(approval_id):
        approver()
        b = body(); decision = b.get("decision"); reason = str(b.get("reason") or "").strip()[:1000]
        a = db.session.get(m.Approval, approval_id)
        if not a or a.task_id not in {t.id for t in visible()}: raise Bad("الطلب غير موجود أو خارج صلاحياتك", 404)
        if a.requested_by == current_user.id: raise Bad("لا يمكنك اعتماد طلبك", 403)
        if decision not in ("approve", "reject"): raise Bad("قرار غير صالح")
        if decision == "reject" and not reason: raise Bad("سبب الرفض مطلوب")
        # Conditional update: only one of two simultaneous decisions can win.
        if not m.Approval.query.filter_by(id=a.id, status="pending").update({"status": decision,
                "decided_by": current_user.id, "decided_at": datetime.now(timezone.utc)}):
            raise Bad("تم اتخاذ القرار مسبقاً", 409)
        t = a.task; old = {"status": t.status, "progress": t.progress}
        if decision == "approve": t.status, t.progress = "done", 100
        else: t.status = "in_progress"
        audit(t, "approval_" + decision, old, {"status": t.status, "progress": t.progress, "reason": reason})
        label = "اعتُمد إكمال" if decision == "approve" else "رُفض إكمال"
        db.session.add(m.Notification(user_id=a.requested_by, text=f"{label}: {t.title}" + (f" — {reason}" if reason else "")))
        db.session.commit()
        return jsonify(ok=True)

    @app.route("/api/notifications", methods=["GET", "POST"])
    @login_required
    def notifications():
        q = m.Notification.query.filter_by(user_id=current_user.id)
        if request.method == "POST":
            q.update({"read": True}); db.session.commit()
        return jsonify(notifications=[{"text": n.text, "read": n.read, "at": n.created_at.isoformat()}
                                      for n in q.order_by(m.Notification.id.desc()).limit(30)])
