"""Build a self-contained, offline browser smoke-test page using the real UI.

No real email accounts, credentials, job sites or external requests are used.
Open the generated page in Chromium, or run it headlessly and inspect #test-results.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'dist' / 'browser-smoke.html'
html = (ROOT / 'static/index.html').read_text(encoding='utf-8')
css = (ROOT / 'static/style.css').read_text(encoding='utf-8')
app = (ROOT / 'static/app.js').read_text(encoding='utf-8')
mock = r'''
const demo = {jobs:[],resumes:[{id:1,label:'AI / ML',filename:'demo-ai.pdf',text_length:1500},{id:2,label:'Software Engineering',filename:'demo-sde.pdf',text_length:1320}],profile:{name:'Demo Candidate',intro:'Computer Engineering student.',github:'',portfolio:''},gmail_connected:false,gmail_configured:false,ai_configured:false};
const testLog=[];
const clone=x=>JSON.parse(JSON.stringify(x));
let nextID=1;
const addDemo=x=>{if(demo.jobs.some(j=>j.url===x.url&&j.email===x.email))return false;demo.jobs.unshift({id:nextID++,status:x.description?'ready':'new',subject:'',body:'',resume_id:null,match_score:null,error:'',...x});return true;};
window.fetch=async(url,options={})=>{
 const path=String(url), method=options.method||'GET', d=typeof options.body==='string'?JSON.parse(options.body):options.body;
 let response={},status=200;
 if(path==='/api/state')response=clone(demo);
 else if(path==='/api/profile'&&method==='PUT'){demo.profile=d;response={ok:true};}
 else if(path==='/api/resumes'&&method==='POST'){demo.resumes.push({id:3,label:d.get('label'),filename:d.get('file').name,text_length:900});response={ok:true};}
 else if(path==='/api/jobs'&&method==='POST'){response={added:addDemo(d)?1:0};}
 else if(path==='/api/import/file'){const rows=(await d.get('file').text()).trim().split(/\r?\n/).slice(1);let added=0;for(const line of rows){const [url,email,company,title,description]=line.split(',');if(addDemo({url,email,company,title,description}))added++;}response={added,duplicates:rows.length-added,skipped:0};}
 else {const m=path.match(/^\/api\/jobs\/(\d+)(?:\/(\w+))?$/); const j=m&&demo.jobs.find(x=>x.id===+m[1]); if(!j){status=404;response={detail:'Route not mocked: '+path};}else if(m[2]==='match'){response=[{id:1,label:'AI / ML',score:84,matched:['python','rag'],missing:['sql']},{id:2,label:'Software Engineering',score:24,matched:['python'],missing:['rag']}];}else if(m[2]==='fetch'){Object.assign(j,{title:j.title||'AI Intern',company:j.company||'Example',description:'Build Python RAG workflows.',status:'ready'});response=j;}else if(m[2]==='draft'&&method==='POST'){Object.assign(j,{subject:'Application for '+j.title,body:'Hello team,\nI built Python RAG workflows.\nBest regards,\nDemo Candidate',resume_id:d.resume_id||1,match_score:84,status:'draft'});response=j;}else if(m[2]==='draft'&&method==='PUT'){Object.assign(j,d);response={ok:true};}else if(m[2]==='status'){j.status=d.status;response={ok:true};}else if(!m[2]&&method==='PUT'){Object.assign(j,d,{status:'ready',body:'',subject:''});response={ok:true};}else{status=404;response={detail:'Route not mocked: '+path};}}
 return new Response(JSON.stringify(response),{status,headers:{'Content-Type':'application/json'}});
};
window.confirm=()=>true;
window.addEventListener('error',e=>testLog.push('JS ERROR: '+e.message));
window.addEventListener('unhandledrejection',e=>testLog.push('REJECTION: '+e.reason));
'''
tests = r'''
(async()=>{
 const $=x=>document.querySelector(x);
 const wait=async(fn,label)=>{for(let i=0;i<80;i++){if(fn())return;await new Promise(r=>setTimeout(r,50));}throw Error('Timeout: '+label);};
 const check=(label,condition)=>{if(!condition)throw Error(label);testLog.push('PASS: '+label);};
 const input=(selector,value)=>{const el=$(selector);if(!el)throw Error('Missing '+selector);el.value=value;el.dispatchEvent(new Event('input',{bubbles:true}));};
 const submit=selector=>{const form=$(selector);form.requestSubmit(form.querySelector('button[type=submit]'));};
 const setFile=(selector,name,body,type)=>{const dt=new DataTransfer();dt.items.add(new File([body],name,{type}));$(selector).files=dt.files;};
 try{
  await wait(()=>$('#importBtn'),'dashboard ready');
  check('Dashboard renders',document.querySelectorAll('.stat').length===4 && $('#jobTable').textContent.includes('Your next opportunity'));
  $('[data-page=settings]').click(); input('#name','Test Candidate');submit('#profileForm');await wait(()=>$('#accountName').textContent==='Test Candidate','profile saved');check('Profile edits update workspace',demo.profile.name==='Test Candidate');
  $('[data-page=resumes]').click();$('#uploadResume').click();input('#label','Data Engineering');setFile('input[name=file]','demo.pdf','%PDF-demo','application/pdf');submit('#resumeForm');await wait(()=>demo.resumes.length===3&&!$('#modal').open&&document.querySelectorAll('.resume-card').length===3,'resume upload');check('Resume upload updates library',document.querySelectorAll('.resume-card').length===3);
  $('[data-page=jobs]').click();$('#importBtn').click();setFile('input[name=file]','jobs.csv','LINKS,EMAIL,Company,Job Title,Description\nhttps://example.com/ai,ai@example.com,Example AI,AI Intern,Python RAG\nhttps://example.com/sde,sde@example.com,Example Software,SDE Intern,React TypeScript','text/csv');submit('#importForm');await wait(()=>demo.jobs.length===2&&!$('#modal').open&&document.querySelectorAll('#jobTable tbody tr').length===2,'import');check('CSV import displays two jobs',document.querySelectorAll('#jobTable tbody tr').length===2);
  input('#search','AI Intern');check('Search filters jobs',document.querySelectorAll('#jobTable tbody tr').length===1);input('#search','');
  $('#addBtn').click();input('#url','https://example.com/new');input('#email','new@example.com');input('#company','Example Research');input('#title','Research Intern');input('#description','');submit('#addForm');await wait(()=>demo.jobs.length===3&&!$('#modal').open&&document.querySelectorAll('#jobTable tbody tr').length===3,'manual add');check('Manual job addition',document.querySelectorAll('#jobTable tbody tr').length===3);
  $('#prepareBtn').click();$('#beginBatch').click();await wait(()=>demo.jobs.every(j=>j.status==='draft')&&$('#batchProgress').textContent.includes('3 drafts prepared')&&document.querySelectorAll('#jobTable .badge.draft').length===3,'bulk preparation');check('Bulk fetch and draft',demo.jobs.every(j=>j.body&&j.resume_id));$('#closeModal').click();
  const id=demo.jobs[0].id;document.querySelector(`[data-job="${id}"]`).click();await wait(()=>$('#draftForm'),'draft editor');check('Draft and attachment shown', $('#draftResume').value==='1' && $('#body').value.includes('Demo Candidate'));input('#subject','Revised application');submit('#draftForm');await wait(()=>demo.jobs[0].subject==='Revised application','save draft');check('Draft edits persist',demo.jobs[0].subject==='Revised application');
  await wait(()=>$('#sendReview'),'review button');$('#sendReview').click();await wait(()=>$('#toast').textContent.includes('Connect Gmail'),'send blocked');check('Sending without Gmail is blocked',demo.jobs[0].status==='draft');$('#closeModal').click();
  $('#filter').value='draft';$('#filter').dispatchEvent(new Event('change'));check('Status filter shows three drafts',document.querySelectorAll('#jobTable tbody tr').length===3);
  check('No JavaScript runtime errors',!testLog.some(x=>/ERROR|REJECTION/.test(x)));
 }catch(e){testLog.push('FAIL: '+e.message);}
 const report=document.createElement('pre');report.id='test-results';report.style.cssText='white-space:pre-wrap;background:#17241f;color:white;padding:18px;margin:20px;';report.textContent=testLog.join('\n');document.body.appendChild(report);document.title=testLog.some(x=>/FAIL|ERROR|REJECTION/.test(x))?'Give Job smoke test FAILED':'Give Job smoke test PASSED';
})();
'''
html=html.replace('<link rel="stylesheet" href="/static/style.css">',f'<style>{css}</style>')
html=html.replace('<script src="/static/app.js" defer></script>',f'<script>{mock}</script><script>{app}</script><script>{tests}</script>')
OUT.parent.mkdir(parents=True,exist_ok=True)
OUT.write_text(html,encoding='utf-8')
print(OUT.resolve())
