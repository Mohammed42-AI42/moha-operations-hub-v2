from tests.test_assistant import app, db, client, login, say, confirm, User, Task

def as_admin():
    with app.app_context():
        u=User(name="ad",email="ad@x",role="admin"); u.set_password("x"*12); db.session.add(u)
        m=User.query.filter_by(email="m@x").first(); m.department_id=1; db.session.commit()
    c=app.test_client(); login(c,"ad@x"); return c

def new(c,**kw): return c.post("/api/tasks",json={"id":"abc","title":"T","assignee_id":"u1",**kw})

def test_crud_permissions_audit(client):
    as_admin(); mgr=app.test_client(); login(mgr,"m@x"); login(client,"a@x")
    other=app.test_client(); login(other,"b@x")
    assert new(client).status_code==403
    assert new(mgr).status_code==201
    assert other.get("/api/tasks/abc").status_code==404
    assert client.patch("/api/tasks/abc",json={"version":1,"title":"Z"}).status_code==403
    r=client.patch("/api/tasks/abc",json={"version":1,"status":"done"}).get_json()
    assert r["pending_approval"] and r["task"]["status"]=="rev"
    assert mgr.patch("/api/tasks/abc",json={"version":1,"title":"Z"}).status_code==409
    assert client.delete("/api/tasks/abc").status_code==403
    assert mgr.delete("/api/tasks/abc").status_code==200
    assert mgr.get("/api/tasks/abc").status_code==404
    from backend.app import AuditLog
    with app.app_context(): assert AuditLog.query.count()==3

def test_comment_author_enforced(client):
    ad=as_admin(); new(ad); login(client,"a@x")
    ad.put("/api/tasks/abc/comments",json={"comments":[{"id":"c1","t":"boss"}]})
    r=client.put("/api/tasks/abc/comments",json={"comments":[{"id":"c2","t":"me","authorId":"fake"}]}).get_json()
    assert sorted((c["t"],c["authorId"]) for c in r["task"]["comments"])==[("boss","u4"),("me","u1")]

def test_migration(client):
    ad=as_admin()
    data={"departments":[{"id":"ld","name":"D"}],"projects":[{"id":"lp","name":"P"}],
          "people":[{"id":"x1","email":"a@x"},{"id":"x2","email":"none@x"}],
          "tasks":[{"id":"l1","title":"Old","assignee_id":"x2","project_id":"lp"}]}
    assert ad.post("/api/migration",json=data).status_code==409
    data["tasks"][0]["assignee_id"]="x1"
    for _ in range(2): assert ad.post("/api/migration",json=data).status_code==200
    with app.app_context(): assert Task.query.filter_by(ext_id="l1").count()==1
    login(client,"a@x"); assert confirm(client,say(client,"Old 40%")).status_code==200
    assert client.get("/api/tasks/l1").get_json()["task"]["progress"]==40
