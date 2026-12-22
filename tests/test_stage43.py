import json, pytest
from tests.test_assistant import app, db, client, login, User, Task
from tests.test_tasks import as_admin, new
from backend import backup

def test_backup_restore_and_rollback(client, tmp_path):
    ad=as_admin(); new(ad); path=str(tmp_path/"b.json")
    with app.app_context():
        backup.dump(db,path)
        with pytest.raises(FileExistsError): backup.dump(db,path)
    ad.delete("/api/tasks/abc")
    with app.app_context(): db.session.remove(); backup.restore(db,path)
    login(ad,"ad@x"); assert ad.get("/api/tasks/abc").status_code==200
    assert new(ad,id="after",title="next id works").status_code==201
    data=json.load(open(path)); data["tables"]["task"]=[]
    json.dump(data,open(tmp_path/"tampered","w"))
    data["tables"]["user"].append(data["tables"]["user"][0]); data["sha256"]=backup._digest(data["tables"])
    json.dump(data,open(tmp_path/"broken","w"))
    with app.app_context():
        db.session.remove(); before=Task.query.count()
        with pytest.raises(ValueError): backup.restore(db,str(tmp_path/"tampered"))
        with pytest.raises(Exception): backup.restore(db,str(tmp_path/"broken"))
        db.session.remove(); assert Task.query.count()==before>0

def test_password_reset_ends_sessions(client):
    ad=as_admin(); login(client,"a@x")
    v=ad.get("/api/org/users/u1").get_json()["item"]["version"]
    r=ad.patch("/api/org/users/u1",json={"version":v,"password":"new-password-123"})
    assert r.status_code==200 and "password" not in r.get_data(as_text=True)
    assert client.get("/api/bootstrap").status_code==401
    assert "password" not in ad.get("/api/activity").get_data(as_text=True)
    assert client.get("/admin").status_code==302

def test_csrf_and_headers(client):
    app.config["WTF_CSRF_ENABLED"]=True
    try:
        assert client.post("/login",data={"email":"a@x","password":"x"*12}).status_code==400
        assert "frame-ancestors 'none'" in client.get("/login").headers["Content-Security-Policy"]
    finally: app.config["WTF_CSRF_ENABLED"]=False

def test_milestones_and_cycles(client):
    ad=as_admin(); login(client,"a@x"); ad.post("/api/org/projects",json={"id":"p1x","name":"P"})
    assert client.post("/api/org/milestones",json={"name":"M","project_id":"p1x"}).status_code==403
    assert ad.post("/api/org/milestones",json={"id":"ms","name":"M","project_id":"p1x"}).status_code==201
    assert new(ad,id="a",milestone_id="ms").status_code==400
    assert new(ad,id="a",milestone_id="ms",project_id="p1x").status_code==201
    assert new(ad,id="b",depends_on="a").status_code==201
    assert ad.patch("/api/tasks/a",json={"version":1,"depends_on":"b"}).status_code==400
    assert ad.patch("/api/tasks/a",json={"version":1,"depends_on":"zzz"}).status_code==400
    assert ad.delete("/api/org/milestones/ms").status_code==409
    got=ad.get("/api/activity?kind=milestones").get_json()["activity"]
    assert got and all(x["kind"]=="milestones" for x in got)
