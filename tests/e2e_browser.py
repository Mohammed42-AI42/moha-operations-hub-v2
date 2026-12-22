import os,sys,tempfile,threading
sys.path.insert(0,'.')
os.environ["DATABASE_URL"]="sqlite:///"+tempfile.mktemp()
from backend.app import app,db,User,Task
from werkzeug.serving import make_server
from playwright.sync_api import sync_playwright
def user(e,r):
    with app.app_context():
        u=User(name=e.split('@')[0],email=e,role=r);u.set_password('x'*12);db.session.add(u);db.session.commit()
user('boss@x','admin')
srv=make_server('127.0.0.1',5077,app,threaded=True);threading.Thread(target=srv.serve_forever,daemon=True).start()
with sync_playwright() as p:
    b=p.chromium.launch();errs=[]
    pg=b.new_page()
    pg.route('**/cdnjs.cloudflare.com/**',lambda r:r.fulfill(body='window.Chart=class{destroy(){}};Chart.defaults={font:{}}',content_type='application/javascript'))
    pg.on('pageerror',lambda e:errs.append(str(e)))
    pg.on('dialog',lambda d:(print('DIALOG',d.message[:200]),d.accept()))
    def login():
        pg.goto('http://127.0.0.1:5077/login');pg.fill('[name=email]','boss@x');pg.fill('[name=password]','x'*12);pg.click('button');pg.wait_for_timeout(1500)
    pg.route('**/tasks-sync.js',lambda r:r.abort()); login()
    people=pg.evaluate("api.people.map(p=>[p.id,p.email||'',api.tasks.filter(t=>t.assigneeId===p.id).length])"); n=pg.evaluate('api.tasks.length'); print('local',n,people)
    for _,e,_c in people:
        if e: user(e.lower(),'employee')
    pg.unroute('**/tasks-sync.js');pg.reload();pg.wait_for_timeout(3000)
    def count():
        with app.app_context(): return Task.query.filter(Task.deleted_at.is_(None)).count()
    print('migrated',count(),'backup',bool(pg.evaluate("localStorage.getItem(KEY+'-premigration')")))
    pg.evaluate("api.tasks.unshift({...task('E2E','E2E',0,'high','new',1,api.people[0].n,0),id:'e2e',cm:[]});render()");pg.wait_for_timeout(1500);print('create',count())
    pg.evaluate("api.tasks.find(t=>t.id==='e2e').state='prog';render()");pg.wait_for_timeout(1500)
    with app.app_context(): print('update',Task.query.filter_by(ext_id='e2e').one().status)
    pg.evaluate("api.tasks.splice(api.tasks.findIndex(t=>t.id==='e2e'),1);render()");pg.wait_for_timeout(1500);print('delete',count())
    pg.evaluate("view='home';shell()");pg.click('[data-act=new][data-i="0"]');pg.fill('dialog [name=title]','من الزر');pg.keyboard.press('Enter');pg.wait_for_timeout(1500);print('after quick create',count())
    pg.evaluate("openTask(0)");pg.keyboard.press('Escape')
    for v in pg.evaluate("NAV.map(n=>n[0])"):
        print('view',v,flush=True);pg.evaluate(f"view='{v}';shell()");pg.wait_for_timeout(100)
    pg.reload();pg.wait_for_timeout(2500);print('after reload',pg.evaluate('api.tasks.length'),'errors',errs[:5]);b.close()
srv.shutdown()
