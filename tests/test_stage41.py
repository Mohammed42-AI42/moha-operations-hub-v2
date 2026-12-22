from tests.test_assistant import app, db, client, login, say, confirm, User
from tests.test_tasks import as_admin, new

def test_approval_flow(client):
    ad=as_admin(); new(ad); login(client,"a@x")
    mgr=app.test_client(); login(mgr,"m@x")
    client.patch("/api/tasks/abc",json={"version":1,"status":"done"})
    assert client.get("/api/approvals").status_code==403
    assert client.post("/api/approvals/1/decision",json={"decision":"approve"}).status_code==403
    assert mgr.get("/api/approvals").get_json()["approvals"][0]["history"]
    url="/api/approvals/1/decision"
    assert mgr.post(url,json={"decision":"reject"}).status_code==400
    assert mgr.post(url,json={"decision":"reject","reason":"ناقص"}).status_code==200
    assert mgr.post(url,json={"decision":"approve"}).status_code==409
    assert client.get("/api/tasks/abc").get_json()["task"]["status"]=="prog"
    assert "ناقص" in client.get("/api/notifications").get_json()["notifications"][0]["text"]

def test_no_self_approval_and_scope(client):
    ad=as_admin(); new(ad); login(client,"a@x")
    client.patch("/api/tasks/abc",json={"version":1,"status":"done"})
    with app.app_context(): User.query.filter_by(email="a@x").first().role="manager"; db.session.commit()
    assert client.post("/api/approvals/1/decision",json={"decision":"approve"}).status_code==403
    with app.app_context(): m=User.query.filter_by(email="m@x").first(); m.department_id=None; db.session.commit()
    other=app.test_client(); login(other,"m@x")
    assert other.post("/api/approvals/1/decision",json={"decision":"approve"}).status_code==404

def test_auth_and_stale_writes(client):
    assert client.get("/api/bootstrap").status_code==401
    ad=as_admin(); new(ad); login(client,"a@x")
    assert ad.patch("/api/tasks/abc",json={"version":1,"title":"new"}).status_code==200
    assert ad.delete("/api/tasks/abc?version=1").status_code==409
    assert ad.put("/api/tasks/abc/comments",json={"version":1,"comments":[]}).status_code==409
    with app.app_context(): User.query.filter_by(email="a@x").first().active=False; db.session.commit()
    assert client.get("/api/tasks/abc").status_code==401

def test_migration_rollback_and_duplicate(client):
    ad=as_admin()
    base={"departments":[],"projects":[{"id":"lp","name":"P"}],"people":[{"id":"x1","email":"a@x"}]}
    bad={**base,"tasks":[{"id":"l1","title":"ok","assignee_id":"x1"},{"id":"l2","title":"","assignee_id":"x1"}]}
    assert ad.post("/api/migration",json=bad).status_code==400
    from backend.app import Project, Task
    with app.app_context(): assert not Project.query.count() and not Task.query.filter_by(ext_id="l1").first()
    good={**base,"tasks":[{"id":"l1","title":"ok","assignee_id":"x1"}]}
    assert ad.post("/api/migration",json=good).status_code==200
    good["tasks"][0]["id"]="other-browser"
    assert ad.post("/api/migration",json=good).status_code==409
