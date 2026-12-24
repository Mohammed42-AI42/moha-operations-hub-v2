# Copyright (c) 2026 Mohammed Ayed Alharthi (محمد عايض الحارثي).
# All rights reserved for the author's original contributions to MOHA.
# Third-party libraries and components remain subject to their respective licenses.
# Authorship/ownership claims must match the actual human contributions and agreements.

import json
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import Flask, jsonify, request, redirect, render_template_string, url_for
from flask_login import LoginManager, UserMixin, current_user, login_user, logout_user, login_required
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect, generate_csrf
from werkzeug.security import generate_password_hash, check_password_hash
from backend import model_provider, tasks_api, org_api, backup, collaboration_api, workflow_api, excel_import

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()

class User(UserMixin, db.Model):
    version = db.Column(db.Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}
    job_title = db.Column(db.String(160))
    name_ar = db.Column(db.String(160))
    name_en = db.Column(db.String(160))
    ext_id = db.Column(db.String(64))
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="employee") # admin, manager, employee
    department_id = db.Column(db.Integer, db.ForeignKey("department.id"))
    active = db.Column(db.Boolean, nullable=False, default=True)
    def get_id(self): return f"{self.id}:{self.password_hash[-16:]}"  # a reset ends old sessions
    def set_password(self, value): self.password_hash = generate_password_hash(value)
    def check_password(self, value): return check_password_hash(self.password_hash, value)

class MigrationBackup(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, nullable=False)
    payload = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    text = db.Column(db.Text, nullable=False)
    read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class ActivityLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    kind = db.Column(db.String(20), nullable=False, index=True)
    object_id = db.Column(db.Integer, nullable=False)
    action = db.Column(db.String(30), nullable=False)
    changes = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class RateHit(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(100), nullable=False, index=True)
    at = db.Column(db.Float, nullable=False)

class Milestone(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    ext_id = db.Column(db.String(64), index=True)
    version = db.Column(db.Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}
    name = db.Column(db.String(240), nullable=False)
    description = db.Column(db.Text)
    status = db.Column(db.String(30))
    due_date = db.Column(db.Date)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), index=True)
    deleted_at = db.Column(db.DateTime(timezone=True))

class Department(db.Model):
    version = db.Column(db.Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}
    description = db.Column(db.Text)
    name_ar = db.Column(db.String(160))
    name_en = db.Column(db.String(160))
    manager_id = db.Column(db.Integer)
    performance = db.Column(db.Integer)
    ext_id = db.Column(db.String(64))
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False, unique=True)

class Project(db.Model):
    version = db.Column(db.Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}
    description = db.Column(db.Text)
    name_ar = db.Column(db.String(200))
    name_en = db.Column(db.String(200))
    objectives = db.Column(db.Text)
    priority = db.Column(db.String(10))
    status = db.Column(db.String(30))
    progress = db.Column(db.Integer)
    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)
    owner_id = db.Column(db.Integer)
    department_id = db.Column(db.Integer, index=True)
    deleted_at = db.Column(db.DateTime(timezone=True))
    ext_id = db.Column(db.String(64))
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)

task_assignees = db.Table(
    "task_assignees",
    db.Column("task_id", db.Integer, db.ForeignKey("task.id", ondelete="CASCADE"), primary_key=True),
    db.Column("user_id", db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), primary_key=True),
)

class Task(db.Model):
    ext_id = db.Column(db.String(64), index=True)
    version = db.Column(db.Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}
    title_en = db.Column(db.String(240))
    priority = db.Column(db.String(10))
    start_date = db.Column(db.Date)
    milestone_id = db.Column(db.String(64))
    depends_on = db.Column(db.String(64))
    comments = db.Column(db.Text)
    deleted_at = db.Column(db.DateTime(timezone=True))
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(240), nullable=False, index=True)
    description = db.Column(db.Text, default="")
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"))
    department_id = db.Column(db.Integer, db.ForeignKey("department.id"))
    assignee_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    progress = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.String(30), nullable=False, default="new")
    due_date = db.Column(db.Date)
    updated_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    assignee = db.relationship("User", foreign_keys=[assignee_id])
    assignees = db.relationship("User", secondary=task_assignees, lazy="selectin")
    project = db.relationship("Project")


class TaskStage(db.Model):
    """Ordered employee hand-off stages for a task/transaction."""
    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id", ondelete="CASCADE"), nullable=False, index=True)
    seq = db.Column(db.Integer, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    title = db.Column(db.String(240), nullable=False, default="")
    due_date = db.Column(db.String(80))
    progress = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.String(20), nullable=False, default="waiting")
    note = db.Column(db.Text, nullable=False, default="")
    received_at = db.Column(db.DateTime(timezone=True))
    forwarded_at = db.Column(db.DateTime(timezone=True))
    completed_at = db.Column(db.DateTime(timezone=True))
    user = db.relationship("User")
    task = db.relationship("Task")


class Meeting(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    ext_id = db.Column(db.String(64), index=True)
    version = db.Column(db.Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}
    title = db.Column(db.String(240), nullable=False)
    title_ar = db.Column(db.String(240))
    title_en = db.Column(db.String(240))
    description = db.Column(db.Text, default="")
    starts_at = db.Column(db.DateTime(timezone=True), nullable=False)
    ends_at = db.Column(db.DateTime(timezone=True), nullable=False)
    category = db.Column(db.String(30), nullable=False, default="meet")
    status = db.Column(db.String(20), nullable=False, default="scheduled")
    location = db.Column(db.String(500), default="")
    participants = db.Column(db.Text, nullable=False, default="[]")
    organizer_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey("department.id"), index=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"))
    deleted_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    organizer = db.relationship("User", foreign_keys=[organizer_id])
    project = db.relationship("Project", foreign_keys=[project_id])

class DocumentRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    ext_id = db.Column(db.String(64), index=True)
    version = db.Column(db.Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}
    title = db.Column(db.String(240), nullable=False)
    title_ar = db.Column(db.String(240))
    title_en = db.Column(db.String(240))
    category = db.Column(db.String(30), nullable=False, default="guide")
    description = db.Column(db.Text, default="")
    owner_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    uploaded_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey("department.id"), index=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"))
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"))
    original_name = db.Column(db.String(255))
    mime_type = db.Column(db.String(120))
    size = db.Column(db.Integer, nullable=False, default=0)
    sha256 = db.Column(db.String(64))
    blob = db.Column(db.LargeBinary)
    deleted_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    owner = db.relationship("User", foreign_keys=[owner_id])
    uploader = db.relationship("User", foreign_keys=[uploaded_by])
    project = db.relationship("Project", foreign_keys=[project_id])
    task = db.relationship("Task", foreign_keys=[task_id])

class AssistantDraft(db.Model):
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False)
    payload = db.Column(db.Text, nullable=False)
    summary = db.Column(db.Text, nullable=False)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class Approval(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False)
    requested_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    status = db.Column(db.String(20), default="pending", nullable=False)
    note = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    decided_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    decided_at = db.Column(db.DateTime(timezone=True))
    task = db.relationship("Task")
    requester = db.relationship("User", foreign_keys=[requested_by])

class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    task_id = db.Column(db.Integer, db.ForeignKey("task.id"), nullable=False)
    action = db.Column(db.String(50), nullable=False)
    old_values = db.Column(db.Text, nullable=False)
    new_values = db.Column(db.Text, nullable=False)
    note = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    actor = db.relationship("User")
    task = db.relationship("Task")

def create_app():
    app = Flask(__name__, static_folder="../frontend", static_url_path="/static")
    app.config.update(
        SECRET_KEY=os.environ.get("MOHA_SECRET_KEY", "dev-only-change-this-secret"),
        SQLALCHEMY_DATABASE_URI=os.environ.get("DATABASE_URL", "sqlite:///moha_dev.db").replace("postgres://", "postgresql://", 1),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        MAX_CONTENT_LENGTH=21 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("MOHA_HTTPS", "0") == "1",
        WTF_CSRF_TIME_LIMIT=None,
    )
    db.init_app(app); login_manager.init_app(app); csrf.init_app(app)
    login_manager.login_view = "login"

    @login_manager.unauthorized_handler
    def unauthorized():
        if request.path.startswith("/api/"): return jsonify(error="انتهت الجلسة، سجّل الدخول"), 401
        return redirect(url_for("login"))

    @login_manager.user_loader
    def load_user(user_id):
        pk, _, _ = user_id.partition(":")
        user = db.session.get(User, int(pk))
        return user if user and user.active and user.get_id() == user_id else None

    @app.get("/")
    @login_required
    def index(): return app.send_static_file("index.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            user = User.query.filter_by(email=request.form.get("email", "").strip().lower(), active=True).first()
            if user and user.check_password(request.form.get("password", "")):
                login_user(user, remember=False)
                return redirect(url_for("index"))
            return render_template_string(LOGIN_HTML, error="بيانات الدخول غير صحيحة")
        return render_template_string(LOGIN_HTML, error="")

    @app.get("/logout")
    @login_required
    def logout():
        logout_user()
        return redirect(url_for("login"))

    @app.get("/api/auth/me")
    def whoami():
        if not current_user.is_authenticated:
            return jsonify(authenticated=False, csrf_token=generate_csrf())
        return jsonify(authenticated=True, csrf_token=generate_csrf(),
                       user={"id":current_user.id,"ext":current_user.ext_id or f"u{current_user.id}","name":current_user.name,"role":current_user.role})

    def allowed_tasks():
        q = Task.query.filter(Task.deleted_at.is_(None))
        if current_user.role == "admin": return q
        if current_user.role == "manager":
            return q.filter(Task.department_id == current_user.department_id, Task.department_id.isnot(None))
        return q.filter(db.or_(Task.assignee_id == current_user.id, Task.assignees.any(User.id == current_user.id)))

    def task_visible(task):
        if task.deleted_at: return False
        if current_user.role == "admin": return True
        if current_user.role == "manager":
            return task.department_id is not None and task.department_id == current_user.department_id
        return task.assignee_id == current_user.id or any(u.id == current_user.id for u in task.assignees)

    def manager_required(fn):
        @wraps(fn)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.role not in ("admin", "manager"): return jsonify(error="هذه العملية تتطلب صلاحية المدير"), 403
            return fn(*args, **kwargs)
        return wrapped

    def admin_required(fn):
        @wraps(fn)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.role != "admin": return jsonify(error="هذه العملية تتطلب صلاحية مسؤول النظام"), 403
            return fn(*args, **kwargs)
        return wrapped

    @app.post("/api/admin/departments")
    @admin_required
    def admin_create_department():
        body=request.get_json(silent=True) or {}
        name=(body.get("name") or "").strip()
        if not name: return jsonify(error="اسم الإدارة مطلوب"),400
        row=Department(name=name); db.session.add(row); db.session.commit()
        return jsonify(id=row.id,name=row.name),201

    @app.post("/api/admin/projects")
    @admin_required
    def admin_create_project():
        body=request.get_json(silent=True) or {}
        name=(body.get("name") or "").strip()
        if not name: return jsonify(error="اسم المشروع مطلوب"),400
        row=Project(name=name); db.session.add(row); db.session.commit()
        return jsonify(id=row.id,name=row.name),201

    @app.post("/api/admin/users")
    @admin_required
    def admin_create_user():
        body=request.get_json(silent=True) or {}
        name=(body.get("name") or "").strip()
        email=(body.get("email") or "").strip().lower()
        password=body.get("password") or ""
        role=body.get("role") or "employee"
        if not name or not email or len(password)<12:
            return jsonify(error="الاسم والبريد وكلمة مرور لا تقل عن 12 حرفاً مطلوبة"),400
        if role not in ("admin","manager","employee"):
            return jsonify(error="الدور غير صالح"),400
        if User.query.filter_by(email=email).first(): return jsonify(error="البريد مسجل مسبقاً"),409
        department_id=body.get("department_id")
        if department_id and not db.session.get(Department,int(department_id)):
            return jsonify(error="الإدارة غير موجودة"),404
        row=User(name=name,email=email,role=role,department_id=department_id)
        row.set_password(password); db.session.add(row); db.session.commit()
        return jsonify(id=row.id,name=row.name,email=row.email,role=row.role),201

    @app.post("/api/admin/tasks")
    @admin_required
    def admin_create_task():
        body=request.get_json(silent=True) or {}
        title=(body.get("title") or "").strip()
        assignee=db.session.get(User,body.get("assignee_id"))
        if not title or not assignee or not assignee.active:
            return jsonify(error="عنوان المعاملة وموظف نشط مطلوبان"),400
        try: progress=max(0,min(99,int(body.get("progress",0))))
        except (TypeError,ValueError): return jsonify(error="نسبة الإنجاز غير صالحة"),400
        project_id=body.get("project_id")
        if project_id and not db.session.get(Project,int(project_id)): return jsonify(error="المشروع غير موجود"),404
        due=None
        if body.get("due_date"):
            try:
                from datetime import date
                due=date.fromisoformat(body["due_date"])
            except ValueError: return jsonify(error="تاريخ الاستحقاق غير صالح"),400
        row=Task(title=title,description=(body.get("description") or "")[:5000],
                 assignee_id=assignee.id,department_id=assignee.department_id,
                 project_id=project_id,progress=progress,
                 status=body.get("status") if body.get("status") in ("new","in_progress","review") else "new",
                 due_date=due)
        db.session.add(row); db.session.commit()
        db.session.add(AuditLog(actor_id=current_user.id,task_id=row.id,action="task_created",
            old_values="{}",new_values=json.dumps(task_json(row),ensure_ascii=False),note="Created by administrator"))
        db.session.commit()
        return jsonify(task=task_json(row)),201

    @app.get("/api/tasks")
    @login_required
    def tasks_list():
        rows = allowed_tasks().order_by(Task.due_date.asc().nullslast()).all()
        return jsonify(tasks=[task_json(t) for t in rows])

    @app.post("/api/assistant/chat")
    @login_required
    def assistant_chat():
        body = request.get_json(silent=True) or {}
        message = (body.get("message") or "").strip()
        if not message or len(message) > 3000: return jsonify(error="اكتب طلباً واضحاً لا يتجاوز 3000 حرف"), 400
        visible = allowed_tasks().all()
        task_context = []
        for t in visible:
            recent = AuditLog.query.filter_by(task_id=t.id).order_by(AuditLog.created_at.desc()).limit(8).all()
            task_context.append({"id":t.id,"title":t.title,"description":t.description or "",
                "progress":t.progress,"status":t.status,"assignee":t.assignee.name,
                "due_date":t.due_date.isoformat() if t.due_date else None,
                "history":[{"actor":entry.actor.name,"action":entry.action,
                    "old":json.loads(entry.old_values),"new":json.loads(entry.new_values),
                    "note":entry.note,"at":entry.created_at.isoformat()} for entry in recent]})
        parsed = ai_parse(message, task_context)
        if parsed.get("kind") == "answer":
            return jsonify(answer=parsed.get("answer") or summarize_tasks(visible, message))
        if parsed.get("kind") != "update":
            return jsonify(answer=parsed.get("answer") or "وضح اسم المعاملة أو الإجراء الذي تريد تسجيله.")
        task = next((t for t in visible if t.id == parsed.get("task_id")), None)
        if not task: return jsonify(answer="لم أتمكن من تحديد معاملة ضمن صلاحيات حسابك. اذكر اسم المعاملة كما يظهر في MOHA.")
        payload = {}
        requested_100 = False
        if parsed.get("progress") is not None:
            try:
                raw_progress = int(parsed["progress"])
                if not 0 <= raw_progress <= 100:
                    return jsonify(answer="نسبة الإنجاز يجب أن تكون بين 0 و100.")
                requested_100 = raw_progress == 100
                payload["progress"] = max(0, min(99, raw_progress))
            except (TypeError, ValueError): pass
        if parsed.get("status") in ("new","in_progress","review"): payload["status"] = parsed["status"]
        if not payload and not parsed.get("note") and not requested_100:
            return jsonify(answer="فهمت أنك تريد تحديث المعاملة، لكن لم يتضح لي التغيير المطلوب. اذكر نسبة الإنجاز أو المرحلة التي اكتمل العمل فيها.")
        # Completion is never directly applied by employee/assistant; it is routed to manager approval.
        explicit_final = bool(re.search(
            r"(أنهيت كل العمل|اكتملت المعاملة بالكامل|خلصت المعاملة كاملة|اكتمل العمل بالكامل|انتهيت من كامل المعاملة|fully completed|all work is complete|finished the entire task|finished everything)",
            message, re.I))
        if parsed.get("status") == "done" and not explicit_final and not requested_100:
            return jsonify(answer="هل تقصد اكتمال المعاملة بالكامل أم اكتمال مرحلة منها فقط؟ لن أرسل طلب الإغلاق النهائي دون توضيح.")
        if parsed.get("status") == "done" or requested_100:
            payload["request_completion"] = True
            payload.pop("progress", None)
        summary = draft_summary(task, payload, parsed.get("note",""))
        draft = AssistantDraft(user_id=current_user.id, task_id=task.id,
            payload=json.dumps({"base":{"progress":task.progress,"status":task.status},"changes":payload,"note":parsed.get("note","")},ensure_ascii=False),
            summary=summary, expires_at=datetime.now(timezone.utc)+timedelta(minutes=15))
        db.session.add(draft); db.session.commit()
        return jsonify(answer="راجعت المعاملة وصغت التحديث التالي. لن أغيّر السجل إلا بعد تأكيدك.", draft={"id":draft.id,"task_title":task.title,"summary":summary})

    @app.post("/api/assistant/confirm")
    @login_required
    def assistant_confirm():
        body = request.get_json(silent=True) or {}
        draft = db.session.get(AssistantDraft, body.get("draft_id",""))
        if not draft or draft.user_id != current_user.id: return jsonify(error="التحديث غير موجود أو لا يخص حسابك"), 404
        # SQLite returns naive datetimes; they were stored as UTC.
        expires = draft.expires_at if draft.expires_at.tzinfo else draft.expires_at.replace(tzinfo=timezone.utc)
        if expires < datetime.now(timezone.utc):
            db.session.delete(draft); db.session.commit()
            return jsonify(error="انتهت صلاحية التحديث. أعد إرسال طلبك."), 410
        task = db.session.get(Task, draft.task_id)
        if not task or not task_visible(task): return jsonify(error="لم تعد تملك صلاحية الوصول إلى هذه المعاملة"), 403
        data = json.loads(draft.payload); changes=data["changes"]; note=data.get("note","")
        old={"progress":task.progress,"status":task.status}
        if current_user.role == "employee" and task.status == "done": return jsonify(error="المهمة مغلقة"), 403
        pending=Approval.query.filter_by(task_id=task.id,status="pending").first()
        if data.get("base") != old or (changes.get("request_completion") and pending):
            db.session.delete(draft); db.session.commit()
            return jsonify(error="تغيرت المعاملة أو يوجد طلب إغلاق معلق. أعد إرسال طلبك."), 409
        if changes.get("request_completion"):
            approval=Approval(task_id=task.id,requested_by=current_user.id,note=note or "طلب إغلاق عبر مساعد MOHA")
            db.session.add(approval)
            db.session.add(AuditLog(actor_id=current_user.id,task_id=task.id,action="completion_requested",
                old_values=json.dumps(old,ensure_ascii=False),new_values=json.dumps({"approval":"pending"},ensure_ascii=False),note=note))
            message="تم إرسال طلب إغلاق المعاملة إلى المدير للموافقة. لم يتم إغلاقها بعد."
        else:
            if "progress" in changes: task.progress=changes["progress"]
            if "status" in changes: task.status=changes["status"]
            db.session.add(AuditLog(actor_id=current_user.id,task_id=task.id,action="assistant_update",
                old_values=json.dumps(old,ensure_ascii=False),new_values=json.dumps({"progress":task.progress,"status":task.status},ensure_ascii=False),note=note))
            message="تم تحديث المعاملة وتسجيل الإجراء باسمك في سجل النشاط."
        db.session.delete(draft); db.session.commit()
        return jsonify(message=message)

    @app.post("/api/assistant/cancel")
    @login_required
    def assistant_cancel():
        body=request.get_json(silent=True) or {}
        draft=db.session.get(AssistantDraft,body.get("draft_id",""))
        if draft and draft.user_id==current_user.id:
            db.session.delete(draft); db.session.commit()
        return jsonify(message="تم إلغاء المسودة")

    @app.get("/api/tasks/<int:task_id>/history")
    @login_required
    def task_history(task_id):
        task=db.session.get(Task,task_id)
        if not task or not task_visible(task): return jsonify(error="المعاملة غير موجودة أو خارج صلاحياتك"),404
        rows=AuditLog.query.filter_by(task_id=task.id).order_by(AuditLog.created_at.desc()).limit(50).all()
        return jsonify(history=[{"actor":x.actor.name,"action":x.action,"old":json.loads(x.old_values),"new":json.loads(x.new_values),"note":x.note,"at":x.created_at.isoformat()} for x in rows])

    @app.cli.command("create-user")
    def create_user():
        import click
        email=click.prompt("Email").strip().lower()
        name=click.prompt("Name")
        role=click.prompt("Role (admin/manager/employee)",default="admin")
        password=click.prompt("Password",hide_input=True,confirmation_prompt=True)
        if role not in ("admin","manager","employee"): raise click.ClickException("Invalid role")
        if User.query.filter_by(email=email).first(): raise click.ClickException("Email already exists")
        user=User(email=email,name=name,role=role); user.set_password(password)
        db.session.add(user); db.session.commit()
        click.echo(f"Created {role}: {email}")

    @app.cli.command("init-db")
    def init_db():
        db.create_all()
        print("MOHA database initialized.")

    tasks_api.register(app)
    org_api.register(app)
    collaboration_api.register(app)
    workflow_api.register(app)
    backup.register(app, db)
    excel_import.register(app, db, {"User": User, "Department": Department, "Task": Task, "MigrationBackup": MigrationBackup, "AuditLog": AuditLog, "Approval": Approval}, backup)
    if app.config["SESSION_COOKIE_SECURE"] and app.config["SECRET_KEY"].startswith(("dev-only", "replace-with")):
        raise RuntimeError("Set MOHA_SECRET_KEY before production use")

    @app.get("/admin")
    @login_required
    def admin_page():
        if current_user.role != "admin": return jsonify(error="للمسؤول فقط"), 403
        return app.send_static_file("admin.html")

    @app.post("/api/account/password")
    @login_required
    def change_password():
        b = request.get_json(silent=True) or {}
        if not current_user.check_password(str(b.get("current", ""))) or len(str(b.get("new", ""))) < 12:
            return jsonify(error="كلمة المرور الحالية خاطئة أو الجديدة أقل من 12 حرفاً"), 400
        current_user.set_password(str(b["new"])); db.session.commit(); login_user(current_user)
        return jsonify(ok=True)

    @app.after_request
    def security_headers(response):
        response.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
            "Referrer-Policy": "same-origin", "Content-Security-Policy":
            "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' data: https://fonts.gstatic.com; "
            "img-src 'self' data: blob:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"})
        if app.config["SESSION_COOKIE_SECURE"]: response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response
    with app.app_context():
        db.create_all()
        tasks_api.ensure_schema(db)
    return app

def task_json(t):
    people = list({u.id: u for u in ([t.assignee] if t.assignee else []) + list(t.assignees)}.values())
    return {"id":t.id,"title":t.title,"description":t.description,"progress":t.progress,"status":t.status,
            "assignee":t.assignee.name,"assignee_ids":[u.id for u in people],"assignees":[u.name for u in people],"due_date":t.due_date.isoformat() if t.due_date else None,
            "project":t.project.name if t.project else None}

def summarize_tasks(tasks, message):
    def val(row, key):
        return row.get(key) if isinstance(row, dict) else getattr(row, key, None)
    if not tasks: return "لا توجد معاملات مسجلة ضمن صلاحيات حسابك حالياً."
    today = datetime.now(timezone.utc).date()
    late=[t for t in tasks if val(t,"due_date") and val(t,"due_date") < today and val(t,"status")!="done"]
    done=[t for t in tasks if val(t,"status")=="done"]
    running=[t for t in tasks if val(t,"status")!="done"]
    if re.search(r"(متأخر|متأخرة|تأخر|overdue|late)",message,re.I):
        return "المعاملات المتأخرة: " + ("، ".join(val(t,"title") for t in late) if late else "لا توجد معاملات متأخرة.")
    if re.search(r"(مكتمل|مكتملة|انتهى|منجز|completed|done)",message,re.I):
        return f"المعاملات المكتملة: {len(done)} من أصل {len(tasks)}."
    return f"لديك {len(tasks)} معاملة ظاهرة لك: {len(done)} مكتملة و{len(running)} غير مكتملة. " + (f"المتأخرة: {len(late)}." if late else "لا توجد متأخرات حالياً.")

def ai_parse(message, tasks):
    # Optional model-assisted intent parsing. The model proposes only; server validates and writes only after user confirmation.
    instructions = (
    "You are MOHA operations assistant. Return only JSON with keys kind, answer, task_id, progress, status, note. "
    "kind is answer, update, or clarify. Use only task IDs in supplied data. "
    "For an update, set progress only when user explicitly states a percentage. "
    "Never infer a percentage from vague phrases. Map 'in progress' to in_progress, review/manager approval to review. "
    "Set status done only when the user clearly says the entire task/transaction is fully complete. "
    "Completion of one stage is not completion of the whole task. The server routes true final completion to manager approval. "
    "If task name is ambiguous or no matching task, use clarify. Never invent facts."
    )
    proposal = model_provider.propose(instructions, {"message": message, "tasks": tasks})
    if proposal:
        return proposal
    # Offline fallback: supports explicit percentages and simple title matching, but is not generative AI.
    pct=re.search(r"(\d{1,3})\s*%",message)
    candidates=[t for t in tasks if t["title"].lower() in message.lower() or message.lower() in t["title"].lower()]
    if not candidates:
        tokens=[w for w in re.split(r"\s+",message) if len(w)>2]
        candidates=[t for t in tasks if any(w.lower() in t["title"].lower() for w in tokens)]
    if re.search(r"(أنهيت|انهيت|أكملت|اكملت|خلصت|اكتمل العمل|finished|completed)",message,re.I):
        if len(candidates)==1:
            return {"kind":"update","task_id":candidates[0]["id"],"status":"done","note":message}
    if pct and len(candidates)==1:
        return {"kind":"update","task_id":candidates[0]["id"],"progress":int(pct.group(1)),"note":message}
    if len(candidates)==1 and re.search(r"(بدأت|أعمل|جاري|قيد التنفيذ|started|working)",message,re.I):
        return {"kind":"update","task_id":candidates[0]["id"],"status":"in_progress","note":message}
    if re.search(r"(متأخر|متأخرة|تأخر|overdue|late)",message,re.I):
        return {"kind":"answer","answer":summarize_tasks([{"title":t["title"],"due_date":datetime.fromisoformat(t["due_date"]).date() if t["due_date"] else None,"status":t["status"]} for t in tasks],message)}
    return {"kind":"clarify","answer":"لم أتمكن من تحديد المعاملة أو التحديث بدقة. اذكر اسم المعاملة كما يظهر في النظام، وحدد نسبة الإنجاز إن كنت تريد تعديلها. لا أستنتج النسبة من وصف عام."}

def draft_summary(task, changes, note):
    parts=[f"المعاملة: {task.title}"]
    if "progress" in changes: parts.append(f"نسبة الإنجاز: {task.progress}% ← {changes['progress']}%")
    if "status" in changes:
        labels={"new":"جديدة","in_progress":"قيد التنفيذ","review":"بانتظار المراجعة","done":"مكتملة"}
        parts.append(f"الحالة: {labels.get(task.status,task.status)} ← {labels.get(changes['status'],changes['status'])}")
    if changes.get("request_completion"): parts.append("طلب إغلاق نهائي: سيرسل للمدير للموافقة")
    if note: parts.append("ملاحظة الموظف: "+note[:700])
    return "\n".join(parts)

LOGIN_HTML = """<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>دخول MOHA</title><style>body{font-family:Tahoma,Arial;background:#f4f6fb;display:grid;place-items:center;min-height:100vh;margin:0}.box{background:white;padding:28px;border-radius:16px;width:min(360px,90vw);box-shadow:0 10px 40px #1232}label{display:grid;gap:7px;margin:14px 0}input{padding:12px;border:1px solid #ccd3e0;border-radius:9px}button{background:#4778f5;color:white;border:0;padding:12px 18px;border-radius:9px;width:100%;cursor:pointer}.err{color:#b22}</style><div class="box"><h2>تسجيل الدخول إلى MOHA</h2><p class="err">{{error}}</p><form method="post"><input type="hidden" name="csrf_token" value="{{ csrf_token() }}"><label>البريد الإلكتروني<input name="email" type="email" required autocomplete="username"></label><label>كلمة المرور<input name="password" type="password" required autocomplete="current-password"></label><button>دخول</button></form></div></html>"""

app = create_app()

# Optional first-deploy bootstrap for hosts without an interactive Shell (e.g. free instances).
# Enable only for a brand-new database; this creates missing tables but is not a schema migration tool.
if os.environ.get("MOHA_AUTO_INIT_DB", "0") == "1":
    with app.app_context():
        db.create_all()
        bootstrap_email = os.environ.get("MOHA_BOOTSTRAP_ADMIN_EMAIL", "").strip().lower()
        bootstrap_password = os.environ.get("MOHA_BOOTSTRAP_ADMIN_PASSWORD", "")
        bootstrap_name = os.environ.get("MOHA_BOOTSTRAP_ADMIN_NAME", "MOHA Administrator").strip()
        if bootstrap_email and bootstrap_password:
            if len(bootstrap_password) < 12:
                raise RuntimeError("MOHA_BOOTSTRAP_ADMIN_PASSWORD must be at least 12 characters")
            existing_users = User.query.count()
            existing_admin = User.query.filter_by(email=bootstrap_email).first()
            if not existing_users:
                admin = User(email=bootstrap_email, name=bootstrap_name or "MOHA Administrator", role="admin")
                admin.set_password(bootstrap_password)
                db.session.add(admin)
                db.session.commit()
            elif existing_admin is None:
                app.logger.warning("Bootstrap admin was not created because the database already contains users")
