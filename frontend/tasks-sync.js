/* Copyright (c) 2026 Mohammed Ayed Alharthi (محمد عايض الحارثي).
 * All rights reserved for the author's original contributions to MOHA.
 * Third-party libraries and components remain subject to their respective licenses.
 * Authorship/ownership claims must match the actual human contributions and agreements.
 */

/* Server sync for tasks. render() calls save(), so every UI change passes through here. */
(()=>{
if(!location.protocol.startsWith('http'))return;
const localSave=save,BK=KEY+'-premigration';
let csrf,on=false,busy=false,snap=new Map(),last='',q=[],state='ok',role,inbox=0;
const MK=KEY+'-me',store=(k,v)=>localStorage.setItem(k,JSON.stringify(v)),read=k=>JSON.parse(localStorage.getItem(k)||'null');
let me_=read(MK);const QK=()=>KEY+'-queue-'+me_.id;
const call=async(method,url,data)=>{const r=await fetch(url,{method,headers:{'Content-Type':'application/json','X-CSRFToken':csrf},body:data&&JSON.stringify(data)});const j=await r.json().catch(()=>({}));if(!r.ok)throw Object.assign(new Error(j.error||r.status),j,{status:r.status});return j};
const ser=x=>({title:x.t[0],title_en:x.t[1],description:x.desc||'',project_id:x.projectId&&x.projectId!=='none'?x.projectId:null,assignee_id:x.assigneeId,assignee_ids:(x.assigneeIds?.length?x.assigneeIds:[x.assigneeId]).filter(Boolean),priority:x.prio,status:x.state,progress:Math.round(x.pct||0),due_date:iso(x.due),start_date:x.s==null?null:iso(x.s),milestone_id:x.milestoneId||'',depends_on:x.dependsOn||''});
const keep=x=>({f:ser(x),c:JSON.stringify(x.cm||[]),v:x.version});
const named=(o,name)=>o&&o[0]===name?o:[name,name];
const set=(o,k,v)=>{if(v!=null)o[k]=v};
function apply(d){
  api.depts.splice(0,api.depts.length,...d.departments.map(r=>{const {mgr,...o}=api.depts.find(x=>x.id===r.id)||{desc:'',perf:0};Object.assign(o,{id:r.id,version:r.version,n:[r.name_ar||r.name,r.name_en||r.name]});set(o,'desc',r.description);set(o,'managerId',r.manager_id);set(o,'perf',r.performance);return o}));
  api.people.splice(0,api.people.length,...d.users.map(u=>{const {dept,...o}=api.people.find(x=>x.id===u.id)||{job:['',''],load:0};return Object.assign(o,{id:u.id,version:u.version,n:[u.name_ar||u.name,u.name_en||u.name],email:u.email,role:u.role==='manager'?'mgr':u.role==='admin'?'admin':'emp',departmentId:u.department_id||'none',job:u.job_title==null?o.job||['','']:named(o.job,u.job_title),on:u.active?(o.on==='off'?'act':o.on||'act'):'off'})}));
  const projects=d.projects.map(r=>{const o=P.find(p=>p.id===r.id)||[r.name,r.name,0];o[0]=r.name_ar||r.name;o[1]=r.name_en||r.name;o.id=r.id;o.version=r.version;set(o,2,r.progress);return [o,r]});
  P.splice(0,P.length,...projects.map(x=>x[0]));
  projects.forEach(([o,r],i)=>{const x=PX(i);set(x,'desc',r.description);set(x,'obj',r.objectives);set(x,'prio',r.priority);set(x,'ownerId',r.owner_id);set(x,'departmentId',r.department_id);set(x,'status',r.status||null);if(r.start_date)x.start=off(r.start_date);if(r.end_date)x.end=off(r.end_date)});
  if(d.org_migrated)api.miles.splice(0,api.miles.length,...d.milestones.map(r=>{const o=api.miles.find(x=>x.id===r.id)||{};return Object.assign(o,{id:r.id,version:r.version,n:named(o.n,r.name),projectId:r.project_id,d:r.due_date?off(r.due_date):0,state:r.status||'new',desc:r.description||''})}));
  if(d.users.some(u=>!u.department_id))api.depts.push({id:'none',n:['—','—']});
  if(!d.projects.length||d.tasks.some(t=>!t.project_id))P.push(Object.assign(['—','—',0],{id:'none'}));
  api.me=d.me;
  api.tasks.splice(0,api.tasks.length,...d.tasks.map(t=>({id:t.id,version:t.version,t:[t.title,t.title_en],desc:t.description,projectId:t.project_id||'none',assigneeId:t.assignee_id,assigneeIds:t.assignee_ids||[t.assignee_id],prio:t.priority,state:t.status,pct:t.progress,due:t.due_date?off(t.due_date):0,s:t.start_date?off(t.start_date):undefined,milestoneId:t.milestone_id,dependsOn:t.depends_on,cm:t.comments,made:0})));
  hydrate();snap=new Map(api.tasks.map(x=>[x.id,keep(x)]));
}
const real=v=>v&&v!=='none'?v:null,day_=v=>v==null?null:iso(v);
const ORG={
 departments:[()=>api.depts,x=>({name:x.n[0],name_ar:x.n[0],name_en:x.n[1],description:x.desc||'',manager_id:x.managerId||null,performance:+x.perf||0})],
 users:[()=>api.people,x=>({name:x.n[0],name_ar:x.n[0],name_en:x.n[1],email:x.email||'',job_title:x.job?.[0]||'',department_id:real(x.departmentId),role:x.role==='mgr'?'manager':x.role==='emp'?'employee':x.role,active:x.on!=='off'})],
 projects:[()=>P,x=>{const m=x.x||{};return{name:x[0],name_ar:x[0],name_en:x[1],progress:Math.round(+x[2]||0),description:m.desc||'',objectives:m.obj||'',priority:m.prio||null,owner_id:m.ownerId||null,department_id:real(m.departmentId),status:m.status||null,start_date:day_(m.start),end_date:day_(m.end)}}]};
ORG.milestones=[()=>api.miles,x=>({name:x.n[0],project_id:real(x.projectId),due_date:day_(x.d),status:x.state||'new',description:x.desc||''})];
const writable=()=>role==='admin'?Object.keys(ORG):role==='manager'?['projects','milestones']:[];
let org={};
const orgSnap=()=>{for(const k in ORG)org[k]=new Map(ORG[k][0]().filter(x=>x.id&&x.id!=='none').map(x=>[x.id,{f:ORG[k][1](x),v:x.version}]))};
function trackOrg(deletes){
  for(const kind of writable()){
    const list=ORG[kind][0]().filter(x=>x.id!=='none'),before=org[kind]||new Map();
    if(deletes){const gone=[...before.keys()].filter(id=>!list.some(x=>x.id===id));if(gone.length===1&&kind!=='users'){const o=before.get(gone[0]);q.push({kind,op:'delete',id:gone[0],v:o.v,name:o.f.name})}else if(gone.length){toast('تعذر حذف السجلات');last=''}continue}
    for(const x of list){
      const old=before.get(x.id),f=ORG[kind][1](x);
      if(!old){q.push({kind,op:'create',id:x.id,data:f,name:f.name});continue}
      const d=Object.fromEntries(Object.entries(f).filter(([k,v])=>v!==old.f[k]));
      if(Object.keys(d).length)q.push({kind,op:'patch',id:x.id,data:d,v:old.v,name:f.name});
    }
  }
}
const snapshot=()=>{snap=new Map(api.tasks.map(x=>[x.id,keep(x)]));orgSnap()};
const persist=()=>{store(QK(),q);paint()};
function track(){
  if(!on)return;hydrate();trackOrg(false);
  const gone=[...snap.keys()].filter(id=>!api.tasks.some(x=>x.id===id));
  if(gone.length>1){toast('تم إيقاف حذف جماعي غير متوقع');last='';return sync()}
  const add=(op,id,data,v,name)=>q.push({op,id,data,v,name});
  for(const id of gone)add('delete',id,null,snap.get(id).v,snap.get(id).f.title);
  for(const x of api.tasks){
    const old=snap.get(x.id),now=keep(x),n=now.f.title;
    if(!old){add('create',x.id,now.f,null,n);continue}
    const d=Object.fromEntries(Object.entries(now.f).filter(([k,v])=>v!==old.f[k]));
    if(Object.keys(d).length)add('patch',x.id,d,old.v,n);
    if(now.c!==old.c)add('comments',x.id,JSON.parse(now.c),old.v,n);
  }
  trackOrg(true);
  snapshot();persist();
}
function overlay(){
  const conv={title:(x,v)=>x.t=[v,x.t[1]],title_en:(x,v)=>x.t=[x.t[0],v],description:'desc',project_id:(x,v)=>x.projectId=v||'none',assignee_id:'assigneeId',assignee_ids:(x,v)=>{x.assigneeIds=v||[x.assigneeId];x.assigneeId=x.assigneeIds[0]},priority:'prio',status:'state',progress:'pct',due_date:(x,v)=>x.due=off(v),start_date:(x,v)=>x.s=v?off(v):undefined,milestone_id:'milestoneId',depends_on:'dependsOn'};
  for(const o of q){
    if(o.kind){overlayOrg(o);continue}
    let x=api.tasks.find(t=>t.id===o.id);
    if(o.op==='delete'){if(x)api.tasks.splice(api.tasks.indexOf(x),1);continue}
    if(o.op==='create'&&!x){x={id:o.id,t:['',''],cm:[],due:0,made:0};api.tasks.unshift(x)}
    if(!x)continue;
    if(o.op==='comments')x.cm=o.data;else for(const [k,v] of Object.entries(o.data)){const c=conv[k];typeof c==='function'?c(x,v):x[c]=v}
  }
  hydrate();snapshot();
}
function overlayOrg(o){
  const list=ORG[o.kind][0]();let x=list.find(r=>r.id===o.id);
  if(o.kind==='milestones'&&o.op!=='delete'){if(!x){if(o.op!=='create')return;x={id:o.id,n:['','']};list.push(x)}const d=o.data;if('name' in d)x.n=[d.name,d.name];if('project_id' in d)x.projectId=d.project_id;if(d.due_date)x.d=off(d.due_date);if('status' in d)x.state=d.status;if('description' in d)x.desc=d.description;return}
  if(o.op==='delete'){if(x)list.splice(list.indexOf(x),1);return}
  if(!x){if(o.op!=='create')return;x=o.kind==='projects'?Object.assign(['','',0],{id:o.id}):{id:o.id,n:['',''],job:['','']};list.push(x)}
  const d=o.data,m=o.kind==='projects'?(x.x=x.x||{}):x;
  if('name' in d){if(o.kind==='projects')x[0]=d.name;else x.n[0]=d.name}if('name_ar' in d){if(o.kind==='projects')x[0]=d.name_ar;else x.n[0]=d.name_ar}if('name_en' in d){if(o.kind==='projects')x[1]=d.name_en;else x.n[1]=d.name_en}
  const to={description:'desc',objectives:'obj',priority:'prio',owner_id:'ownerId',manager_id:'managerId',performance:'perf',email:'email',department_id:'departmentId'};
  for(const k in to)if(k in d)m[to[k]]=d[k];
  if('progress' in d)x[2]=d.progress;if('job_title' in d)x.job=[d.job_title,d.job_title];if('status' in d)m.status=d.status;if('department_id' in d)m.departmentId=d.department_id;
  if('role' in d)x.role=d.role==='manager'?'mgr':d.role==='employee'?'emp':d.role;if('active' in d)x.on=d.active?'act':'off';
  if(d.start_date)m.start=off(d.start_date);if(d.end_date)m.end=off(d.end_date);
}
const url=o=>o.kind?'/api/org/'+o.kind+'/'+o.id:'/api/tasks/'+o.id;
const send=o=>{const u=url(o);if(o.kind&&o.op==='create')return call('POST','/api/org/'+o.kind,{id:o.id,...o.data});if(o.kind&&o.op==='patch')return call('PATCH',u,{version:o.v,...o.data});return o.op==='create'?call('POST','/api/tasks',{id:o.id,...o.data}):o.op==='patch'?call('PATCH',u,{version:o.v,...o.data}):o.op==='comments'?call('PUT',u+'/comments',{version:o.v,comments:o.data}):call('DELETE',u+'?version='+o.v)};
async function applied(o,e){ // a lost response must not turn a successful retry into a conflict
  if(o.op==='delete')return e.status===404;
  if(o.op==='comments')return false;
  try{const r=await call('GET',url(o)),t=r.task||r.item;if(Object.entries(o.data).every(([k,v])=>(t[k]||'')===(v||''))){o.newV=t.version;return true}}catch{}
  return false;
}
async function sync(){
  if(busy||!on)return;busy=true;
  try{
    const who=await call('GET','/api/auth/me');csrf=who.csrf_token;
    if(!who.authenticated||who.user.ext!==me_.id)throw Object.assign(new Error('auth'),{status:401});
    const blocked=new Set();
    for(const o of [...q]){
      if(o.conflict||blocked.has(o.id)){blocked.add(o.id);continue}
      let v;
      try{const r=await send(o);v=(r.task||r.item)?.version;if(r.pending_approval)toast('أُرسل طلب الإغلاق للمدير')}
      catch(e){
        if(!e.status||e.status>=500||e.status===401)throw e;
        if(await applied(o,e))v=o.newV;else{o.conflict=e.message;blocked.add(o.id);persist();continue}
      }
      q.splice(q.indexOf(o),1);if(v)q.forEach(n=>{if(n.id===o.id&&!n.conflict)n.v=v});persist();
    }
    const d=await call('GET','/api/bootstrap');
    if(role!=='employee')inbox=(await call('GET','/api/approvals')).approvals.length;
    else inbox=(await call('GET','/api/notifications')).notifications.filter(n=>!n.read).length;
    api.pending=role==='employee'?0:inbox;
    track();
    const sig=JSON.stringify([d,q]);
    if(sig!==last&&!document.querySelector('dialog[open]')){last=sig;apply(d);overlay();shell()}
    state='ok';
  }catch(e){state=e.status===401?'auth':'offline'}
  busy=false;paint();
}
const el=(tag,text,parent,fn)=>{const n=document.createElement(tag);n.textContent=text||'';if(fn)n.onclick=fn;parent?.append(n);return n};
const bar_=el('div','',document.body);bar_.id='moha-sync';bar_.style.cssText='position:fixed;bottom:12px;inset-inline-start:12px;z-index:50;display:flex;gap:6px';
const chip=el('button','',bar_,()=>conflicts()),adm=el('button','الإدارة',bar_,()=>location.assign('/admin')),box=el('button','',bar_,()=>center());
function paint(){
  const c=q.filter(o=>o.conflict).length;
  chip.textContent=c?'⚠ تعارض: '+c:state==='auth'?'سجّل الدخول للمزامنة ('+q.length+')':state==='offline'?'غير متصل — بانتظار: '+q.length:q.length?'جارٍ المزامنة: '+q.length:'✓ متزامن';
  box.textContent=(role==='employee'?'الإشعارات':'الموافقات')+' ('+inbox+')';bar_.hidden=!on;adm.hidden=role!=='admin';
}
function dialog(title){const d=el('dialog','',document.body);d.className='card';d.style.cssText='width:min(560px,92vw);max-height:85vh;overflow:auto;color:inherit;background:var(--card,Canvas)';el('h2',title,d);el('button','إغلاق',d,()=>d.close());d.onclose=()=>{d.remove();last='';sync()};d.showModal();return d}
function conflicts(){
  if(state==='auth')return location.assign('/login');
  if(!q.some(o=>o.conflict))return sync();
  const d=dialog('تعارضات المزامنة');
  for(const id of new Set(q.filter(o=>o.conflict).map(o=>o.id))){
    const mine=q.filter(o=>o.id===id),row=el('div','',d);
    el('p',mine[0].name+' — '+mine.find(o=>o.conflict).conflict,row);
    const info=el('pre','تعديلك: '+JSON.stringify(mine.map(o=>o.data||o.op)),row);info.style.whiteSpace='pre-wrap';
    call('GET',url(mine[0])).then(r=>info.textContent+='\nالخادم: '+JSON.stringify(Object.fromEntries(mine.flatMap(o=>Object.keys(o.data||{})).map(k=>[k,(r.task||r.item)[k]])))).catch(e=>info.textContent+='\n'+e.message);
    el('button','أعد إرسال تعديلي',row,async()=>{try{const v=mine[0].op==='create'?null:(x=>(x.task||x.item).version)(await call('GET',url(mine[0])));mine.forEach(o=>{o.v=v;delete o.conflict});persist();d.close()}catch(e){toast(e.message)}});
    el('button','اعتمد نسخة الخادم',row,()=>{if(!confirm('سيُلغى تعديلك (تبقى نسخة منه في المتصفح). متابعة؟'))return;store(KEY+'-discarded',[...(read(KEY+'-discarded')||[]),...mine]);q=q.filter(o=>o.id!==id);persist();d.close()});
  }
}
async function center(){
  try{
    if(role==='employee'){const n=(await call('POST','/api/notifications',{})).notifications,d=dialog('الإشعارات');n.forEach(x=>el('p',x.text+' · '+x.at.slice(0,10),d));return}
    const rows=(await call('GET','/api/approvals')).approvals,d=dialog('مركز الموافقات');
    if(!rows.length)el('p','لا توجد طلبات معلقة',d);
    for(const a of rows){
      const r=el('div','',d);el('h3',a.task,r);el('p',a.employee+' · '+a.progress+'% · '+a.submitted.slice(0,10),r);
      const h=el('details','',r);el('summary','سجل المهمة',h);a.history.forEach(x=>el('p',x.at.slice(0,16)+' · '+x.actor+' · '+x.action,h));
      if(a.own){el('p','لا يمكنك اعتماد طلبك',r);continue}
      const why=el('textarea','',r);why.placeholder='سبب الرفض (إلزامي عند الرفض)';
      for(const [k,label] of [['approve','اعتماد'],['reject','رفض']])el('button',label,r,async()=>{try{await call('POST','/api/approvals/'+a.id+'/decision',{decision:k,reason:why.value});r.remove();toast('تم')}catch(e){toast(e.message)}});
    }
  }catch(e){toast(e.message)}
}
save=()=>{localSave();track();if(q.length)sync()};
async function migrateOrg(d){
  hydrate();P.forEach((p,i)=>PX(i));
  const data=Object.fromEntries(Object.keys(ORG).map(k=>[k,ORG[k][0]().filter(x=>x.id).map(x=>({id:x.id,...ORG[k][1](x)}))]));
  if(!localStorage.getItem(KEY+'-pre42'))localStorage.setItem(KEY+'-pre42',localStorage.getItem(KEY)||'');
  try{
    const t=await call('POST','/api/migration/org',{...data,dry_run:true});
    if(!confirm(['معاينة الترحيل (لن تُستبدل بيانات الخادم)','حقول ستُملأ: '+t.would_fill,'ستُنشأ: '+t.create.join('، '),'تعارضات (تبقى قيمة الخادم): '+t.conflicts.join('، '),'لن تُستورد: '+t.skipped.join('، ')].join('\n')))return d;
    const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/json'}));a.download='moha-org-backup.json';a.click();
    await call('POST','/api/migration/org',data);return await call('GET','/api/bootstrap');
  }catch(e){toast(e.message);return d}
}
async function begin(d){me_={id:d.me,role:d.role};store(MK,me_);role=d.role;q=read(QK())||[];if(role==='admin'&&!d.org_migrated&&!q.length)d=await migrateOrg(d);on=true;last='';apply(d);overlay();shell();await sync()}
async function migrate(){
  const raw=localStorage.getItem(KEY)||'';
  const data={tasks:api.tasks.map(x=>({id:x.id,...ser(x),comments:x.cm||[]})),projects:P.map(p=>({id:p.id,name:p[0]})),departments:api.depts.map(d=>({id:d.id,name:d.n[0]})),people:api.people.map(p=>({id:p.id,email:p.email||'',department_id:p.departmentId})),raw};
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/json'}));a.download='moha-backup.json';a.click();
  try{
    await call('POST','/api/migration',{...data,dry_run:true});
    const r=await call('POST','/api/migration',data),d=await call('GET','/api/bootstrap');
    if(!r.ids.every(id=>d.tasks.some(t=>t.id===id)))throw new Error('فشل التحقق');
    await begin(d);toast('تم ترحيل المهام');
  }catch(e){alert(e.message+(e.unmatched?'\n'+e.unmatched.join('\n'):''))}
}
document.addEventListener('change',e=>{if(on&&(e.target.id==='as'||(e.target.dataset.role!==undefined&&role!=='admin'))){e.stopImmediatePropagation();shell()}},true);
addEventListener('online',sync);addEventListener('offline',()=>{state='offline';paint()});
if(me_){role=me_.role;api.me=me_.id;q=read(QK())||[];on=true;hydrate();snapshot();}
paint();
(async()=>{
  const who=await call('GET','/api/auth/me');csrf=who.csrf_token;
  if(!localStorage.getItem(BK))localStorage.setItem(BK,localStorage.getItem(KEY)||'');
  if(who.authenticated){
    const d=await call('GET','/api/bootstrap');
    if(d.migrated)await begin(d);
    else if(d.role==='admin'&&confirm('ترحيل مهام هذا المتصفح إلى الخادم؟ ستُنزّل نسخة احتياطية أولاً.'))await migrate();
  }else if(on){state='auth';paint()}
})().catch(()=>{state='offline';paint()});
setInterval(sync,5000);
})();
