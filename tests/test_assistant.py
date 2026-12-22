import os, tempfile, pytest
os.environ["DATABASE_URL"]=os.environ.get("TEST_DATABASE_URL") or "sqlite:///"+tempfile.mktemp()
os.environ.pop("OPENAI_API_KEY",None); os.environ.pop("MOHA_AI_PROVIDER",None)
from backend.app import app, db, User, Task, Department, Approval
app.config.update(TESTING=True, WTF_CSRF_ENABLED=False, LOGIN_LIMIT=1000, WRITE_LIMIT=10000)

@pytest.fixture
def client():
    with app.app_context():
        db.drop_all(); db.create_all()
        d=Department(name="D"); db.session.add(d); db.session.commit()
        def user(email,role,dep):
            u=User(name=email,email=email,role=role,department_id=dep); u.set_password("x"*12)
            db.session.add(u); db.session.commit(); return u
        a=user("a@x","employee",d.id); user("b@x","employee",d.id); user("m@x","manager",None)
        db.session.add_all([Task(title="Monthly report",assignee_id=a.id,department_id=d.id),
                            Task(title="Orphan",assignee_id=a.id)]); db.session.commit()
    return app.test_client()

def login(c,e): c.post("/login",data={"email":e,"password":"x"*12})
def say(c,m): return c.post("/api/assistant/chat",json={"message":m}).get_json()
def confirm(c,r): return c.post("/api/assistant/confirm",json={"draft_id":r["draft"]["id"]})

def test_confirm_writes(client):
    login(client,"a@x"); r=say(client,"Monthly report 80%")
    assert confirm(client,r).status_code==200
    with app.app_context(): assert db.session.get(Task,1).progress==80

def test_other_user_cannot_confirm(client):
    login(client,"a@x"); r=say(client,"Monthly report 80%")
    other=app.test_client(); login(other,"b@x")
    assert confirm(other,r).status_code==404

def test_100_percent_requests_approval_once(client):
    login(client,"a@x")
    one,two=say(client,"Monthly report 100%"),say(client,"Monthly report 100%")
    confirm(client,one); confirm(client,two)
    with app.app_context():
        assert Approval.query.count()==1 and db.session.get(Task,1).status!="done"

def test_stale_draft_rejected(client):
    login(client,"a@x"); old,new=say(client,"Monthly report 30%"),say(client,"Monthly report 60%")
    confirm(client,new); assert confirm(client,old).status_code==409

def test_manager_without_department_sees_nothing(client):
    login(client,"m@x"); assert client.get("/api/tasks").get_json()["tasks"]==[]

def test_deactivated_user_loses_session(client):
    login(client,"a@x")
    with app.app_context(): User.query.filter_by(email="a@x").first().active=False; db.session.commit()
    assert client.get("/api/tasks").status_code!=200

def test_provider_down_falls_back(client, monkeypatch):
    monkeypatch.setenv("MOHA_AI_PROVIDER","local"); monkeypatch.setenv("MOHA_AI_BASE_URL","http://127.0.0.1:1/v1")
    login(client,"a@x"); assert "draft" in say(client,"Monthly report 40%")

def test_model_cannot_touch_hidden_task(client, monkeypatch):
    from backend import model_provider
    monkeypatch.setattr(model_provider,"propose",lambda *a:{"kind":"update","task_id":1,"progress":50})
    login(client,"b@x"); assert "draft" not in say(client,"update it")
