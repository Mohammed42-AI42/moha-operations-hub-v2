from tests.test_assistant import app, db, client, login
from tests.test_tasks import as_admin, new

def add(c,kind,**kw): return c.post("/api/org/"+kind,json=kw)

def test_org_permissions_and_relations(client):
    ad=as_admin(); login(client,"a@x"); mgr=app.test_client(); login(mgr,"m@x")
    for c in (client,mgr):
        assert add(c,"departments",name="X").status_code==403
        assert c.patch("/api/org/users/u1",json={"version":1,"role":"admin"}).status_code==403
    assert client.get("/api/activity").status_code==403
    assert add(client,"projects",name="P").status_code==403
    assert add(mgr,"projects",id="p-m",name="P",department_id=None).get_json()["item"]["department_id"]=="d1"
    assert add(ad,"projects",name="B",owner_id="nope").status_code==400
    assert add(ad,"projects",name="B",start_date="2026-02-01",end_date="2026-01-01").status_code==400
    assert mgr.patch("/api/org/projects/p-m",json={"version":9,"progress":5}).status_code==409
    assert mgr.patch("/api/org/projects/p-m",json={"version":1,"progress":5}).status_code==200

def test_delete_and_deactivate(client):
    ad=as_admin(); new(ad); login(client,"a@x")
    assert ad.delete("/api/org/departments/d1").status_code==409
    add(ad,"departments",id="d2x",name="Two")
    assert ad.delete("/api/org/departments/d1?move_to=d2x").status_code==200
    v=ad.get("/api/org/users/u1").get_json()["item"]["version"]
    off={"version":v,"active":False}
    assert ad.patch("/api/org/users/u1",json=off).status_code==409   # open tasks
    ad.delete("/api/tasks/abc")
    from backend.app import Task
    with app.app_context():
        for t in Task.query.filter_by(assignee_id=1): t.status="done"
        db.session.commit()
    assert ad.patch("/api/org/users/u1",json=off).status_code==200
    assert client.get("/api/bootstrap").status_code==401
    assert ad.patch("/api/org/users/u1",json={"version":v+1,"active":True}).status_code==200

def test_org_migration_never_overwrites(client):
    ad=as_admin(); add(ad,"projects",id="lp",name="Server")
    data={"projects":[{"id":"lp","name":"Browser","description":"d"}]}
    assert ad.post("/api/migration/org",json={**data,"dry_run":True}).get_json()["would_fill"]==1
    assert ad.get("/api/org/projects/lp").get_json()["item"]["description"] is None
    assert ad.post("/api/migration/org",json=data).status_code==200
    item=ad.get("/api/org/projects/lp").get_json()["item"]
    assert item["name"]=="Server" and item["description"]=="d"
    assert ad.post("/api/migration/org",json=data).status_code==409

def test_rate_limit(client):
    app.config["LOGIN_LIMIT"]=0
    try: assert client.post("/login",data={}).status_code==429
    finally: app.config["LOGIN_LIMIT"]=1000
