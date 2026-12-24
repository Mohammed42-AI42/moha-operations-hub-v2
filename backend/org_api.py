# Copyright (c) 2026 Mohammed Ayed Alharthi (محمد عايض الحارثي).
# All rights reserved for the author's original contributions to MOHA.
# Third-party libraries and components remain subject to their respective licenses.
# Authorship/ownership claims must match the actual human contributions and agreements.

"""Departments, employees and projects. Same database, same session, all checks on the server."""
import json, secrets, time
from datetime import date, datetime, timezone
from flask import jsonify, request
from flask_login import current_user, login_required

FIELDS = {"departments": ("name", "name_ar", "name_en", "description", "manager_id", "performance"),
          "users": ("name", "name_ar", "name_en", "email", "job_title", "department_id", "role", "active", "password"),
          "projects": ("name", "name_ar", "name_en", "description", "objectives", "priority", "progress", "start_date",
                       "end_date", "department_id", "owner_id", "status"),
          "milestones": ("name", "description", "status", "due_date", "project_id")}
REFS = {"manager_id": "users", "owner_id": "users", "department_id": "departments", "project_id": "projects"}
PREFIX = {"departments": "d", "users": "u", "projects": "p", "milestones": "m"}

def register(app):
    from backend import app as m
    from backend.tasks_api import Bad
    db = m.db
    models = {"departments": m.Department, "users": m.User, "projects": m.Project, "milestones": m.Milestone}

    @app.before_request
    def rate_limit():  # per process; put a shared limiter in front of multiple workers
        if request.method in ("GET", "HEAD", "OPTIONS"): return
        limit = app.config.get("LOGIN_LIMIT", 10) if request.path == "/login" else app.config.get("WRITE_LIMIT", 240)
        key, now, table = f"{request.remote_addr}|{request.path == '/login'}", time.time(), m.RateHit.__table__
        with db.engine.begin() as c:  # stored in the database so every worker process sees it
            c.execute(table.delete().where(table.c.at < now - 60))
            if c.execute(db.select(db.func.count()).where(table.c.key == key)).scalar() >= limit:
                return jsonify(error="طلبات كثيرة، حاول بعد دقيقة"), 429
            c.execute(table.insert().values(key=key, at=now))

    def ext(kind, pk):
        row = db.session.get(models[kind], pk) if pk else None
        return (row.ext_id or f"{PREFIX[kind]}{row.id}") if row else None

    def find(kind, key):
        model, p, key = models[kind], PREFIX[kind], str(key or "")
        row = model.query.filter_by(ext_id=key).first()
        if not row and key.startswith(p) and key[1:].isdigit():
            row = db.session.get(model, int(key[1:]))
            row = row if row and not row.ext_id else None
        return None if row is None or getattr(row, "deleted_at", None) else row

    def out(kind, row):
        data = {"id": row.ext_id or f"{PREFIX[kind]}{row.id}", "version": row.version}
        for f in FIELDS[kind]:
            if f == "password": continue
            v = getattr(row, f)
            if f in REFS: v = ext(REFS[f], v)
            elif isinstance(v, date): v = v.isoformat()
            data[f] = v
        return data

    def assign(kind, row, data):
        if set(data) - set(FIELDS[kind]): raise Bad("حقول غير مسموحة")
        for f, v in data.items():
            if f in REFS:
                target = find(REFS[f], v) if v else None
                if v and (not target or getattr(target, "active", True) is False): raise Bad("مرجع غير صالح: " + f)
                v = target.id if target else None
            elif f == "name":
                v = str(v or "").strip()[:160]
                if not v: raise Bad("الاسم مطلوب")
                if kind == "departments" and m.Department.query.filter(m.Department.name == v, m.Department.id != row.id).first():
                    raise Bad("اسم الإدارة مستخدم", 409)
            elif f == "email":
                v = str(v or "").strip().lower()
                if "@" not in v: raise Bad("بريد غير صالح")
                if m.User.query.filter(m.User.email == v, m.User.id != row.id).first(): raise Bad("البريد مسجل مسبقاً", 409)
            elif f == "role":
                if v not in ("admin", "manager", "employee"): raise Bad("الدور غير صالح")
            elif f == "active": v = bool(v)
            elif f == "password":
                if len(str(v)) < 12: raise Bad("كلمة المرور 12 حرفاً على الأقل")
                row.set_password(str(v)); continue
            elif f in ("progress", "performance"):
                if v is not None and (not isinstance(v, (int, float)) or not 0 <= v <= 100): raise Bad("نسبة غير صالحة")
                v = None if v is None else int(v)
            elif kind == "projects" and f == "status":
                if v not in (None, "new", "prog", "done", "late"): raise Bad("حالة المشروع غير صالحة")
            elif f in ("start_date", "end_date", "due_date"):
                try: v = date.fromisoformat(v) if v else None
                except (TypeError, ValueError): raise Bad("تاريخ غير صالح")
            else: v = None if v is None else str(v)[:5000]
            setattr(row, f, v)
        if kind == "projects" and row.start_date and row.end_date and row.end_date < row.start_date:
            raise Bad("تاريخ النهاية قبل البداية")

    def log(kind, row, action, changes):
        changes.pop("password", None)
        db.session.add(m.ActivityLog(actor_id=current_user.id, kind=kind, object_id=row.id,
                       action=action, changes=json.dumps(changes, ensure_ascii=False, default=str)))

    def allow(kind, row=None):
        if current_user.role == "admin": return
        own = current_user.department_id
        if current_user.role == "manager" and own:
            if kind == "projects" and (row is None or row.department_id == own): return
            if kind == "milestones":
                project = row and db.session.get(m.Project, row.project_id or 0)
                if row is None or (project and project.department_id == own): return
        raise Bad("لا تملك صلاحية هذه العملية", 403)

    def get(kind, key):
        row = find(kind, key) if kind in models else None
        if not row: raise Bad("غير موجود", 404)
        return row

    def body():
        b = request.get_json(silent=True)
        if not isinstance(b, dict): raise Bad("طلب غير صالح")
        return b

    @app.get("/api/org/<kind>/<key>")
    @login_required
    def org_read(kind, key):
        row = get(kind, key); allow(kind, row)
        return jsonify(item=out(kind, row))

    @app.post("/api/org/<kind>")
    @login_required
    def org_create(kind):
        if kind not in models: raise Bad("غير موجود", 404)
        allow(kind); b = body(); key = str(b.pop("id", "") or "")[:64] or None
        if key and models[kind].query.filter_by(ext_id=key).first(): raise Bad("السجل موجود", 409)
        if not b.get("name") or (kind == "users" and not b.get("email")): raise Bad("الاسم والبريد مطلوبان")
        row = models[kind](ext_id=key)
        if kind == "users": row.set_password(secrets.token_urlsafe(32))  # unusable until an admin sets one
        with db.session.no_autoflush:
            assign(kind, row, b)
            if current_user.role == "manager" and kind == "projects": row.department_id = current_user.department_id
            if kind == "milestones":
                if not row.project_id: raise Bad("المشروع مطلوب")
                allow(kind, row)
        db.session.add(row); db.session.flush(); log(kind, row, "created", dict(b)); db.session.commit()
        return jsonify(item=out(kind, row)), 201

    @app.patch("/api/org/<kind>/<key>")
    @login_required
    def org_update(kind, key):
        row = get(kind, key); allow(kind, row); b = body()
        if b.pop("version", None) != row.version: raise Bad("عدّل مستخدم آخر السجل", 409)
        if current_user.role == "manager" and "department_id" in b: raise Bad("لا يمكنك نقل المشروع", 403)
        if kind == "users":
            if row.id == current_user.id and (b.get("active") is False or b.get("role", row.role) != row.role):
                raise Bad("لا يمكنك تعطيل حسابك أو تغيير دورك", 409)
            if b.get("active") is False and m.Task.query.filter(m.Task.assignee_id == row.id,
                    m.Task.deleted_at.is_(None), m.Task.status != "done").first():
                raise Bad("أعد إسناد مهام الموظف المفتوحة أولاً", 409)
        with db.session.no_autoflush:
            assign(kind, row, b)
            allow(kind, row)
        log(kind, row, "updated", dict(b)); db.session.commit()
        return jsonify(item=out(kind, row))

    @app.delete("/api/org/<kind>/<key>")
    @login_required
    def org_delete(kind, key):
        row = get(kind, key); allow(kind, row)
        if request.args.get("version") not in (None, str(row.version)): raise Bad("عدّل مستخدم آخر السجل", 409)
        if kind == "users": raise Bad("عطّل الحساب بدلاً من حذفه", 409)
        if kind == "projects":
            if m.Task.query.filter_by(project_id=row.id).filter(m.Task.deleted_at.is_(None)).first():
                raise Bad("المشروع مرتبط بمهام", 409)
            if m.Milestone.query.filter_by(project_id=row.id, deleted_at=None).first(): raise Bad("المشروع مرتبط بمراحل", 409)
            row.deleted_at = datetime.now(timezone.utc)
        elif kind == "milestones":
            if m.Task.query.filter_by(milestone_id=row.ext_id or f"m{row.id}", deleted_at=None).first():
                raise Bad("المرحلة مرتبطة بمهام", 409)
            row.deleted_at = datetime.now(timezone.utc)
        else:
            dependents = [model.query.filter_by(department_id=row.id) for model in (m.User, m.Task, m.Project)]
            move = request.args.get("move_to")
            if move:  # explicit safe resolution
                target = get("departments", move)
                if target.id == row.id: raise Bad("اختر إدارة أخرى")
                for q in dependents:
                    for item in q: item.department_id = target.id
            elif any(q.first() for q in dependents):
                raise Bad("الإدارة تحتوي سجلات مرتبطة", 409)
            db.session.flush(); db.session.delete(row)
        log(kind, row, "deleted", {"name": row.name, "move_to": request.args.get("move_to")}); db.session.commit()
        return jsonify(ok=True)

    @app.get("/api/activity")
    @login_required
    def activity():  # read only: there is no write route for audit records
        if current_user.role != "admin": raise Bad("للمسؤول فقط", 403)
        names = {u.id: u.name for u in m.User.query}
        kind, needle = request.args.get("kind", ""), request.args.get("q", "").lower()
        def item(x, k, obj, changes): return {"actor": names.get(x.actor_id, "?"), "kind": k, "object": obj,
            "action": x.action, "changes": changes[:500], "at": x.created_at.isoformat()}
        def rows(model): return model.query.order_by(model.id.desc()).limit(2000)
        merged = [item(x, x.kind, x.object_id, x.changes) for x in rows(m.ActivityLog) if x.kind != "migration"]
        merged += [item(x, "tasks", x.task_id, f"{x.old_values} → {x.new_values}") for x in rows(m.AuditLog)]
        found = [x for x in merged if (not kind or x["kind"] == kind) and needle in " ".join(map(str, x.values())).lower()]
        return jsonify(activity=sorted(found, key=lambda x: x["at"], reverse=True)[:200])

    @app.post("/api/migration/org")
    @login_required
    def migrate_org():
        """Fill EMPTY server fields from browser data. Existing values are never overwritten."""
        if current_user.role != "admin": raise Bad("للمسؤول فقط", 403)
        b = body()
        if m.ActivityLog.query.filter_by(action="org_migrated_v2").first(): raise Bad("تم الترحيل مسبقاً", 409)
        filled, created, conflicts, skipped = 0, [], [], []
        try:
            for kind in ("departments", "users", "projects", "milestones"):
                for src in b.get(kind, []):
                    data = {f: v for f, v in src.items() if f in FIELDS[kind] and f not in ("password", "role", "active")
                            and v not in (None, "")}
                    row = find(kind, src["id"])
                    if not row:
                        gone = models[kind].query.filter_by(ext_id=src["id"]).first()
                        twin = kind != "users" and models[kind].query.filter_by(name=data.get("name")).first()
                        if kind == "users" or gone or twin or not data.get("name"):  # accounts are never auto-created
                            skipped.append(f"{kind}: {data.get('email') or data.get('name')}"); continue
                        row = models[kind](ext_id=src["id"])
                        assign(kind, row, data); db.session.add(row); db.session.flush()
                        log(kind, row, "imported", data); created.append(f"{kind}: {row.name}"); continue
                    have = out(kind, row)
                    conflicts += [f"{kind} {have['name']}: {f}" for f, v in data.items() if have[f] not in (None, "", v)]
                    empty = {f: v for f, v in data.items() if have[f] in (None, "")}
                    assign(kind, row, empty); filled += len(empty)
        except (KeyError, TypeError):
            raise Bad("بيانات غير صالحة")
        report = {"would_fill": filled, "create": created, "conflicts": conflicts, "skipped": skipped}
        if b.get("dry_run"):
            db.session.rollback(); return jsonify(report)
        db.session.add(m.ActivityLog(actor_id=current_user.id, kind="migration", object_id=0,
                       action="org_migrated_v2", changes=json.dumps(b, ensure_ascii=False)))
        db.session.commit()
        return jsonify(report)

    def org_snapshot():
        u, own = current_user, current_user.department_id
        users = m.User.query
        if u.role != "admin":
            users = users.filter_by(active=True).filter((m.User.department_id == own) if own else (m.User.id == u.id))
        projects = m.Project.query.filter(m.Project.deleted_at.is_(None))
        if u.role != "admin":
            used = db.session.query(m.Task.project_id).filter(m.Task.deleted_at.is_(None), m.Task.project_id.isnot(None),
                (m.Task.department_id == own) if u.role == "manager" else db.or_(m.Task.assignee_id == u.id, m.Task.assignees.any(m.User.id == u.id)))
            projects = projects.filter(db.or_(m.Project.department_id.is_(None), m.Project.department_id == own,
                                              m.Project.id.in_(used)))
        return {"users": [out("users", x) for x in users], "projects": [out("projects", x) for x in projects],
                "departments": [out("departments", x) for x in m.Department.query],
                "org_migrated": bool(m.ActivityLog.query.filter_by(action="org_migrated_v2").first()),
                "milestones": [out("milestones", x) for x in m.Milestone.query.filter(m.Milestone.deleted_at.is_(None),
                    m.Milestone.project_id.in_([p.id for p in projects]))]}
    app.extensions["org_snapshot"] = org_snapshot
