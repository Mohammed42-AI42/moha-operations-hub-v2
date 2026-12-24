/* Copyright (c) 2026 Mohammed Ayed Alharthi (محمد عايض الحارثي).
 * All rights reserved for the author's original contributions to MOHA.
 * Third-party libraries and components remain subject to their respective licenses.
 * Authorship/ownership claims must match the actual human contributions and agreements.
 */

/* MOHA Stage 4.4 — server-backed meetings and documents UI.
   Uses the existing Flask session, CSRF token, API and visual design. */
(() => {
  if (!location.protocol.startsWith('http')) return;
  const oldPage = page;
  let csrf = '', meetings = [], documents = [], loading = false, lastLoad = 0;
  const $c = s => document.querySelector(s);
  const escC = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const apiCall = async (method, url, data) => {
    const r = await fetch(url, {method, credentials:'same-origin', headers:{'Content-Type':'application/json','X-CSRFToken':csrf}, body:data===undefined?undefined:JSON.stringify(data)});
    const j = await r.json().catch(()=>({}));
    if (!r.ok) throw Object.assign(new Error(j.error || `HTTP ${r.status}`), {status:r.status});
    return j;
  };
  const offset = d => Math.round((new Date(d).setHours(0,0,0,0)-new Date().setHours(0,0,0,0))/86400000);
  const localInput = v => { const d = new Date(v); const p=n=>String(n).padStart(2,'0'); return `${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`; };
  const isoInput = v => new Date(v).toISOString();
  const personName = id => { const p=api.people.find(x=>x.id===id); return p?.n?.[L] || '—'; };
  const projectName = id => { const p=P.find(x=>x.id===id); return p?.[L] || '—'; };
  const syncCalendar = () => {
    api.events = meetings.map(m => {
      const st=new Date(m.starts_at), en=new Date(m.ends_at), p=n=>String(n).padStart(2,'0');
      const x=[m.title_ar||m.title,m.title_en||m.title,offset(st),`${p(st.getHours())}:${p(st.getMinutes())}`,m.category||'meet'];
      Object.assign(x,{id:m.id,until:`${p(en.getHours())}:${p(en.getMinutes())}`,st:m.status==='cancelled'?'cxl':m.status==='completed'?'done':m.status==='in_progress'?'run':'sch',place:m.location||'',people:(m.participants||[]).map(personName).join('، '),org:personName(m.organizer_id),departmentId:m.department_id,projectId:m.project_id,version:m.version,starts_at:m.starts_at,ends_at:m.ends_at});
      return x;
    });
    api.docs = documents.map(d => {
      const x={id:d.id,version:d.version,n:[d.title_ar||d.title,d.title_en||d.title],cat:d.category,owner:[personName(d.owner_id),personName(d.owner_id)],ownerId:d.owner_id,d:offset(d.created_at||new Date()),body:d.description||'',projectId:d.project_id,taskId:d.task_id,departmentId:d.department_id,original_name:d.original_name,size:d.size,has_file:d.has_file};
      return x;
    });
  };
  async function load(force=false) {
    if (loading || (!force && Date.now()-lastLoad<4500)) return;
    loading=true;
    try {
      const who=await fetch('/api/auth/me',{credentials:'same-origin'}).then(r=>r.json());
      csrf=who.csrf_token||csrf;
      if (!who.authenticated) return;
      const [a,b]=await Promise.all([apiCall('GET','/api/meetings'),apiCall('GET','/api/documents')]);
      meetings=a.meetings||[]; documents=b.documents||[]; syncCalendar(); lastLoad=Date.now();
      if (view==='meet'||view==='docs'||view==='kb') render();
    } catch(e) { if (e.status===401) location.assign('/login'); }
    finally { loading=false; }
  }
  function modalC(title, html, submit) {
    const d=document.createElement('dialog'); d.className='card'; d.style.cssText='width:min(680px,94vw);max-height:88vh;overflow:auto;color:inherit;background:var(--card,Canvas)';
    d.innerHTML=`<h2>${escC(title)}</h2><form method="dialog" id="moha-collab-form">${html}<div class="row" style="margin-top:14px"><button class="primary" type="submit">${L?'Save':'حفظ'}</button><button type="button" data-cancel>${L?'Cancel':'إلغاء'}</button></div></form>`;
    document.body.append(d); d.querySelector('[data-cancel]').onclick=()=>d.close();
    d.querySelector('form').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.currentTarget);try{await submit(f,d);d.close();await load(true);toast(L?'Saved':'تم الحفظ');}catch(err){toast(err.message||'تعذر الحفظ');}};
    d.onclose=()=>d.remove(); d.showModal();
  }
  const label=(a,b)=>L?b:a;
  const field=(name,caption,type='text',value='',required=false,extra='')=>`<label>${label(caption,caption)}<input name="${name}" type="${type}" value="${escC(value)}" ${required?'required':''} ${extra}></label>`;
  const select=(name,caption,opts,value='')=>`<label>${label(caption,caption)}<select name="${name}">${opts.map(([v,n])=>`<option value="${escC(v)}" ${String(v)===String(value)?'selected':''}>${escC(n)}</option>`).join('')}</select></label>`;
  function meetingForm(row) {
    const m=row||{}, start=m.starts_at?localInput(m.starts_at):localInput(new Date(Date.now()+3600000)), end=m.ends_at?localInput(m.ends_at):localInput(new Date(Date.now()+7200000));
    const canEdit=me().role==='admin'||me().role==='mgr'; if(!canEdit)return;
    const participants=(m.participants||[]);
    modalC(row?label('تعديل الاجتماع','Edit meeting'):label('اجتماع جديد','New meeting'),
      field('title',label('عنوان الاجتماع','Meeting title'),'text',m.title||'',true)+field('starts_at',label('البداية','Start'),'datetime-local',start,true)+field('ends_at',label('النهاية','End'),'datetime-local',end,true)+field('location',label('الموقع','Location'),'text',m.location||'')+
      select('category',label('التصنيف','Category'),[['meet',label('اجتماع','Meeting')],['deadline',label('موعد نهائي','Deadline')],['reminder',label('تذكير','Reminder')]],m.category||'meet')+
      select('project_id',label('المشروع','Project'),[['', '—'],...P.filter(p=>p.id&&p.id!=='none').map(p=>[p.id,p[L]])],m.project_id||'')+
      `<label>${label('المشاركون','Participants')}<select name="participants" multiple size="5">${api.people.filter(p=>p.on!=='off').map(p=>`<option value="${escC(p.id)}" ${participants.includes(p.id)?'selected':''}>${escC(p.n[L])}</option>`).join('')}</select></label>`+
      `<label>${label('الوصف','Description')}<textarea name="description" rows="3">${escC(m.description||'')}</textarea></label>`, async f=>{
        const data={title:f.get('title'),starts_at:isoInput(f.get('starts_at')),ends_at:isoInput(f.get('ends_at')),location:f.get('location'),category:f.get('category'),project_id:f.get('project_id')||null,participants:f.getAll('participants'),description:f.get('description')};
        if(new Date(data.ends_at)<=new Date(data.starts_at))throw new Error(label('وقت النهاية يجب أن يكون بعد البداية','End time must be after start time'));
        if(row) await apiCall('PATCH',`/api/meetings/${encodeURIComponent(row.id)}`,{version:row.version,...data});
        else await apiCall('POST','/api/meetings',data);
      });
  }
  function documentForm(row) {
    const role=me().role; if(role==='emp'&&!row) {
      // Employees may upload only against a task they own.
    }
    const tasks=api.tasks.filter(t=>role!=='emp'||t.assigneeId===me().id);
    const projects=P.filter(p=>p.id&&p.id!=='none');
    const html=field('title',label('عنوان المستند','Document title'),'text',row?.title||'',true)+
      select('category',label('التصنيف','Category'),[['policy',label('سياسة','Policy')],['proc',label('إجراء','Procedure')],['guide',label('دليل','Guide')],['res',label('مرجع','Reference')],['faq',label('أسئلة شائعة','FAQ')]],row?.category||'guide')+
      select('project_id',label('المشروع','Project'),[['','—'],...projects.map(p=>[p.id,p[L]])],row?.project_id||'')+
      select('task_id',label('المهمة المرتبطة','Linked task'),[['','—'],...tasks.map(t=>[t.id,t.t[L]])],row?.task_id||'')+
      `<label>${label('الوصف','Description')}<textarea name="description" rows="3">${escC(row?.description||'')}</textarea></label>`+
      (row?'':`<label>${label('الملف','File')}<input name="file" type="file" required accept=".pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.png,.jpg,.jpeg,.txt,.csv"></label>`);
    modalC(row?label('تعديل المستند','Edit document'):label('رفع مستند','Upload document'),html,async f=>{
      if(row){await apiCall('PATCH',`/api/documents/${encodeURIComponent(row.id)}`,{version:row.version,title:f.get('title'),category:f.get('category'),project_id:f.get('project_id')||null,task_id:f.get('task_id')||null,description:f.get('description')});return;}
      const fd=new FormData(); for(const [k,v] of f.entries())fd.append(k,v);
      if(role==='mgr')fd.append('department_id',me().departmentId);
      const r=await fetch('/api/documents',{method:'POST',credentials:'same-origin',headers:{'X-CSRFToken':csrf},body:fd});const j=await r.json().catch(()=>({}));if(!r.ok)throw new Error(j.error||`HTTP ${r.status}`);
    });
  }
  // Legacy browser records may contain prototype/demo content. Never import them automatically.
  function legacyAvailable(){ return false; }
  function legacyPayload(){
    const z=JSON.parse(localStorage.getItem('moha-v4')||'null'), a=z?.api||{};
    const events=(a.events||[]).map(r=>{const o=(r&&Array.isArray(r.v))?Object.assign([...r.v],r.o||{}):r;const today=Math.round(new Date().setHours(0,0,0,0)/86400000);const gap=today-(+z.day||today);const start=new Date();start.setDate(start.getDate()+(+o[2]||0)-gap);const tm=String(o[3]||'10:00').split(':');start.setHours(+tm[0]||0,+tm[1]||0,0,0);const end=new Date(start);const et=String(o.until||`${String((start.getHours()+1)%24).padStart(2,'0')}:${String(start.getMinutes()).padStart(2,'0')}`).split(':');end.setHours(+et[0]||0,+et[1]||0,0,0);return {id:o.id,title:o[0]||'Meeting',title_ar:o[0],title_en:o[1]||o[0],starts_at:start.toISOString(),ends_at:end.toISOString(),category:['meet','deadline','reminder'].includes(o[4])?o[4]:'meet',status:o.st==='cxl'?'cancelled':o.st==='done'?'completed':o.st==='run'?'in_progress':'scheduled',location:o.place||'',participants:[]};});
    const docs=(a.docs||[]).map(o=>({id:o.id,title:o.n?.[0]||o.title||'Document',title_ar:o.n?.[0]||o.title,title_en:o.n?.[1]||o.title,category:['policy','proc','guide','res','faq'].includes(o.cat)?o.cat:'guide',description:o.body||o.description||'',owner_id:(api.people.some(p=>p.id===(o.ownerId||o.owner_id))?(o.ownerId||o.owner_id):null),project_id:(P.some(p=>p.id===o.projectId)?o.projectId:null),task_id:(api.tasks.some(t=>t.id===o.taskId)?o.taskId:null)}));
    return {meetings:events,documents:docs};
  }
  async function migrateLegacy(){
    const data=legacyPayload();
    const preview=await apiCall('POST','/api/collaboration/migration',{...data,dry_run:true});
    if(!confirm(`${label('معاينة ترحيل بيانات المتصفح','Browser data migration preview')}\n${label('اجتماعات ستُنشأ','Meetings to create')}: ${preview.meetings_to_create}\n${label('مستندات ستُنشأ','Document records to create')}: ${preview.documents_to_create}\n${label('تعارضات','Conflicts')}: ${preview.conflicts.length}\n${label('سجلات مستبعدة','Skipped')}: ${preview.skipped.length}\n${preview.note}\n${label('سيتم حفظ نسخة محلية قبل الترحيل. متابعة؟','A local backup will be saved before migration. Continue?')}`))return;
    localStorage.setItem('moha-v4-collaboration-pre44',JSON.stringify(data));
    const blob=new Blob([JSON.stringify(data,null,2)],{type:'application/json'}),a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='moha-collaboration-pre44-backup.json';a.click();URL.revokeObjectURL(a.href);
    await apiCall('POST','/api/collaboration/migration',data);await load(true);
  }
  function collabPage(v) {
    const main=$c('#main'), title=label(v==='meet'?'الاجتماعات':'المستندات',v==='meet'?'Meetings':'Documents');
    const q=$c('#pq')?.value?.toLowerCase()||'';
    if(v==='meet') {
      const rows=meetings.filter(m=>[m.title,m.title_ar,m.title_en,m.location].join(' ').toLowerCase().includes(q));
      main.innerHTML=`<div><small class="muted">MOHA / ${title}</small><h1>${title}</h1><p class="muted">${label('اجتماعات محفوظة في قاعدة بيانات النظام ومتاحة حسب الصلاحيات.','Meetings stored in the system database and shown according to permissions.')}</p></div><div class="row"><input id="pq" type="search" placeholder="${label('بحث في الاجتماعات','Search meetings')}" value="${escC(q)}" style="max-width:260px">${me().role==='admin'||me().role==='mgr'?`<button class="primary" data-meet-add>${label('إضافة اجتماع','Add meeting')}</button>`:''}${me().role==='admin'&&legacyAvailable()?`<button data-collab-migrate>${label('ترحيل بيانات المتصفح','Migrate browser data')}</button>`:''}</div><div class="tiles">${rows.map(m=>`<article class="card"><h3>${escC(L?(m.title_en||m.title):(m.title_ar||m.title))}</h3><p class="muted">${escC(new Date(m.starts_at).toLocaleString(L?'en-GB':'ar-SA'))} – ${escC(new Date(m.ends_at).toLocaleTimeString(L?'en-GB':'ar-SA',{hour:'2-digit',minute:'2-digit'}))}</p><p>${escC(m.location||'—')}</p><p class="muted">${label('المنظم','Organizer')}: ${escC(personName(m.organizer_id))} · ${label('المشاركون','Participants')}: ${escC((m.participants||[]).map(personName).join('، ')||'—')}</p><div class="row">${me().role==='admin'||me().role==='mgr'?`<button data-meet-edit="${escC(m.id)}">${label('تعديل','Edit')}</button><button data-meet-delete="${escC(m.id)}">${label('إلغاء','Cancel')}</button>`:''}</div></article>`).join('')||`<p class="muted">${label('لا توجد اجتماعات مسجلة.','No meetings found.')}</p>`}</div>`;
    } else {
      const rows=documents.filter(d=>[d.title,d.title_ar,d.title_en,d.original_name,d.description].join(' ').toLowerCase().includes(q));
      main.innerHTML=`<div><small class="muted">MOHA / ${title}</small><h1>${title}</h1><p class="muted">${label('المستندات ومرفقاتها محفوظة في قاعدة بيانات النظام.','Documents and attachments are stored in the system database.')}</p></div><div class="row"><input id="pq" type="search" placeholder="${label('بحث في المستندات','Search documents')}" value="${escC(q)}" style="max-width:260px"><button class="primary" data-doc-add>${label('رفع مستند','Upload document')}</button>${me().role==='admin'&&legacyAvailable()?`<button data-collab-migrate>${label('ترحيل بيانات المتصفح','Migrate browser data')}</button>`:''}</div><div class="tiles">${rows.map(d=>`<article class="card"><h3>${escC(L?(d.title_en||d.title):(d.title_ar||d.title))}</h3><p class="muted">${escC(d.category)} · ${escC(d.original_name||label('لا يوجد ملف مرفق','No attached file'))}</p><p>${escC(d.description||'')}</p><p class="muted">${label('المالك','Owner')}: ${escC(personName(d.owner_id))} · ${label('الحجم','Size')}: ${d.size?Math.ceil(d.size/1024)+' KB':'—'}</p><div class="row">${d.has_file?`<a href="/api/documents/${encodeURIComponent(d.id)}/download">${label('تنزيل الملف','Download file')}</a>`:''}${me().role==='admin'||me().role==='mgr'?`<button data-doc-edit="${escC(d.id)}">${label('تعديل','Edit')}</button><button data-doc-delete="${escC(d.id)}">${label('حذف','Delete')}</button>`:''}</div></article>`).join('')||`<p class="muted">${label('لا توجد مستندات مسجلة.','No documents found.')}</p>`}</div>`;
    }
  }
  page=function(){if(view==='meet'||view==='docs')return collabPage(view);return oldPage();};
  document.addEventListener('click',e=>{
    const b=e.target.closest('[data-meet-add],[data-meet-edit],[data-meet-delete],[data-doc-add],[data-doc-edit],[data-doc-delete],[data-collab-migrate]');if(!b)return;
    if(b.hasAttribute('data-collab-migrate')){migrateLegacy().catch(x=>toast(x.message));return;}
    if(b.hasAttribute('data-meet-add'))meetingForm(null);
    if(b.dataset.meetEdit)meetingForm(meetings.find(x=>x.id===b.dataset.meetEdit));
    if(b.dataset.meetDelete){const m=meetings.find(x=>x.id===b.dataset.meetDelete);if(m&&confirm(label('إلغاء هذا الاجتماع؟','Cancel this meeting?')))apiCall('DELETE',`/api/meetings/${encodeURIComponent(m.id)}?version=${m.version}`).then(()=>load(true)).catch(x=>toast(x.message));}
    if(b.hasAttribute('data-doc-add'))documentForm(null);
    if(b.dataset.docEdit)documentForm(documents.find(x=>x.id===b.dataset.docEdit));
    if(b.dataset.docDelete){const d=documents.find(x=>x.id===b.dataset.docDelete);if(d&&confirm(label('حذف هذا المستند؟','Delete this document?')))apiCall('DELETE',`/api/documents/${encodeURIComponent(d.id)}?version=${d.version}`).then(()=>load(true)).catch(x=>toast(x.message));}
  });
  document.addEventListener('input',e=>{if(e.target.id==='pq'&&(view==='meet'||view==='docs'))collabPage(view)});
  (async()=>{await load(true);})();
  setInterval(()=>load(false),5000);
})();
