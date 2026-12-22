import os,sys,tempfile,threading
sys.path.insert(0,'.')
os.environ["DATABASE_URL"]="sqlite:///"+tempfile.mktemp()
from backend.app import app,db,User,Task,Department
from werkzeug.serving import make_server
from playwright.sync_api import sync_playwright
with app.app_context():
    d=Department(name='D');db.session.add(d);db.session.commit()
    for n,r in (('admin','admin'),('mgr','manager'),('emp','employee')):
        u=User(name=n,email=n+'@x',role=r,department_id=d.id);u.set_password('x'*12);db.session.add(u)
    db.session.commit();db.session.add(Task(title='T1',assignee_id=3,department_id=d.id));db.session.commit()
srv=make_server('127.0.0.1',5078,app,threaded=True);threading.Thread(target=srv.serve_forever,daemon=True).start()
def get(a):
    with app.app_context(): return getattr(Task.query.first(),a)
with sync_playwright() as p:
    b=p.chromium.launch();errs=[]
    def page(who,w=1280):
        c=b.new_context(viewport={'width':w,'height':800});pg=c.new_page()
        pg.route('**/cdnjs.cloudflare.com/**',lambda r:r.fulfill(body='window.Chart=class{destroy(){}};Chart.defaults={font:{}}',content_type='application/javascript'))
        pg.on('pageerror',lambda e:errs.append(who+': '+str(e)));pg.on('dialog',lambda d:d.accept())
        pg.goto('http://127.0.0.1:5078/login');pg.fill('[name=email]',who+'@x');pg.fill('[name=password]','x'*12);pg.click('button');pg.wait_for_timeout(1500)
        return c,pg
    chip=lambda pg:pg.inner_text('#moha-sync')
    ec,emp=page('emp',390)
    ec.set_offline(True);emp.evaluate("api.tasks[0].state='prog';api.tasks[0].pct=40;render()");emp.wait_for_timeout(800)
    print('offline:',chip(emp).split('\n')[0],'| server',get('progress'))
    ec.set_offline(False);emp.wait_for_timeout(6500);print('online:',get('progress'),chip(emp).split('\n')[0])
    ac,adm=page('admin')
    ec.set_offline(True);emp.evaluate("api.tasks[0].pct=60;render()")
    adm.evaluate("api.tasks[0].pct=70;render()");adm.wait_for_timeout(1500)
    ec.set_offline(False);emp.wait_for_timeout(6500);print('conflict:',get('progress'),chip(emp).split('\n')[0])
    emp.click('#moha-sync button >> nth=0');emp.wait_for_timeout(500);emp.get_by_text('أعد إرسال تعديلي').click();emp.wait_for_timeout(1500);print('resolved:',get('progress'))
    emp.evaluate("api.tasks[0].state='done';render()");emp.wait_for_timeout(1500)
    mc,mgr=page('mgr',390);mgr.wait_for_timeout(5500);mgr.click('#moha-sync button >> nth=2');mgr.wait_for_timeout(500)
    mgr.fill('dialog textarea','ناقص');mgr.get_by_role('button',name='رفض').click();mgr.wait_for_timeout(1500);print('rejected:',get('status'))
    emp.wait_for_timeout(5500);print('employee sees:',chip(emp).split('\n')[-1])
    for n,pg in (('emp390',emp),('mgr390',mgr),('admin1280',adm)):
        print(n,'overflow px',pg.evaluate('document.documentElement.scrollWidth-innerWidth'))
    mgr.screenshot(path='/tmp/mgr.png')
    print('errors',errs[:4]);b.close()
srv.shutdown()
