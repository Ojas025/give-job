"""Local extraction, matching, and drafting. Never sends mail."""
import csv, io, re, socket, ipaddress, math
from collections import Counter
from html.parser import HTMLParser
from urllib.parse import urlparse, urljoin, parse_qs
import requests

MAX_DOWNLOAD = 2_000_000
EMAIL = re.compile(r'^[A-Za-z0-9.!#$%&\'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$')
SKILLS = ['python','javascript','typescript','react','node.js','fastapi','django','flask','java','c++','rust','go','sql','postgresql','mongodb','redis','docker','kubernetes','aws','git','rest api','machine learning','deep learning','llm','rag','langchain','langgraph','agentic','computer vision','opencv','pytorch','tensorflow','nlp','embeddings','vector search','faiss','scikit-learn','data structures','testing','html','css','tailwind','api','prompt engineering','ocr','distributed systems','automation','backend','frontend','full stack','model evaluation']
STOP = set('the and for you our with are that will have from this your role job work team into their they can about more years skills experience build using apply we at an or on to of in as is a be by it'.split())

def public_url(url):
    p = urlparse(url)
    if p.scheme not in ('https','http') or not p.hostname or p.username or p.password or p.port not in (None,80,443):
        raise ValueError('Use a public HTTP(S) job URL.')
    try:
        ips = {x[4][0] for x in socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme=='https' else 80), type=socket.SOCK_STREAM)}
    except OSError as exc:
        raise ValueError('Could not resolve this website.') from exc
    if not ips or any(not ipaddress.ip_address(x).is_global for x in ips):
        raise ValueError('Private or local network addresses are not allowed.')
    return url

def download(url):
    for _ in range(6):
        public_url(url)
        with requests.get(url, timeout=(7,15), stream=True, allow_redirects=False, headers={'User-Agent':'Give Job/1.0 (personal job research)'}) as r:
            if r.is_redirect:
                url = urljoin(url, r.headers['Location']); continue
            r.raise_for_status()
            chunks=[]; size=0
            for chunk in r.iter_content(65536):
                size += len(chunk)
                if size > MAX_DOWNLOAD: raise ValueError('Page is too large. Paste its description instead.')
                chunks.append(chunk)
            return b''.join(chunks).decode(r.encoding or 'utf-8', errors='replace')
    raise ValueError('Too many redirects.')

class JobParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]; self.title=[]; self.skip=0; self.in_title=False; self.scripts=[]; self.ld=False
    def handle_starttag(self, tag, attrs):
        if tag == 'script' and dict(attrs).get('type') == 'application/ld+json': self.ld=True; self.scripts.append('')
        if tag in ('script','style','noscript','nav','footer','header','svg'): self.skip+=1
        if tag=='title': self.in_title=True
        if tag in ('p','li','h1','h2','h3','div','br','section'): self.parts.append('\n')
    def handle_endtag(self,tag):
        if tag in ('script','style','noscript','nav','footer','header','svg'): self.skip=max(0,self.skip-1)
        if tag=='script': self.ld=False
        if tag=='title': self.in_title=False
    def handle_data(self,data):
        if self.ld: self.scripts[-1]+=data
        if self.in_title: self.title.append(data)
        if not self.skip: self.parts.append(data)

def extract_job(html):
    import json
    p=JobParser(); p.feed(html)
    def walk(x):
        if isinstance(x,dict):
            if x.get('@type')=='JobPosting' or 'JobPosting' in (x.get('@type') if isinstance(x.get('@type'),list) else []): return x
            for v in x.values():
                hit=walk(v)
                if hit: return hit
        elif isinstance(x,list):
            for v in x:
                hit=walk(v)
                if hit: return hit
    for raw in p.scripts:
        try: job=walk(json.loads(raw))
        except (ValueError,TypeError): continue
        if job and job.get('description'):
            q=JobParser(); q.feed(str(job['description'])); org=job.get('hiringOrganization') or {}
            desc=clean_text(''.join(q.parts)); return {'title':str(job.get('title',''))[:150],'company':str(org.get('name',''))[:100] if isinstance(org,dict) else '', 'description':desc[:24000]}
    desc=clean_text(''.join(p.parts)); title=clean_text(' '.join(p.title))
    if len(desc)<160: raise ValueError('No readable description. Paste the job description manually (some sites require sign-in or JavaScript).')
    return {'title':title[:150],'company':'','description':desc[:24000]}

def clean_text(x):
    return '\n'.join(re.sub(r'\s+',' ',line).strip() for line in x.splitlines() if line.strip())

def sheet_csv_url(url):
    p=urlparse(url); match=re.fullmatch(r'/spreadsheets/d/([A-Za-z0-9_-]+)/(?:edit|view|export)/?',p.path)
    if p.scheme!='https' or p.hostname!='docs.google.com' or not match: raise ValueError('Enter a Google Sheets sharing URL, or upload a CSV/XLSX export.')
    gid=parse_qs(p.query).get('gid',parse_qs(p.fragment).get('gid',['0']))[0]
    if not gid.isdigit(): raise ValueError('Invalid sheet tab ID.')
    return f'https://docs.google.com/spreadsheets/d/{match.group(1)}/export?format=csv&gid={gid}'

def parse_rows(rows):
    if not rows: raise ValueError('The spreadsheet is empty.')
    header=[re.sub(r'[^a-z0-9]+',' ',str(x or '').lower()).strip() for x in rows[0]]
    def find(names): return next((i for i,h in enumerate(header) if h in names),None)
    link=find({'url','link','links','job url','job link','job links','job posting','job posting url'})
    email=find({'email','emails','recruiter email','contact email','email address'})
    title=find({'title','role','job title','position'}); comp=find({'company','company name','organization'}); desc=find({'description','jd','job description'})
    if link is None or email is None: raise ValueError('First row must contain job URL (or LINKS) and EMAIL columns.')
    result=[]; skipped=0
    for row in rows[1:501]:
        def at(i): return str(row[i] or '').strip() if i is not None and i<len(row) else ''
        url, address=at(link),at(email).lower()
        if not url and not address: continue
        if not EMAIL.fullmatch(address) or urlparse(url).scheme not in ('http','https'): skipped+=1; continue
        result.append({'url':url[:2000], 'email':address,'title':at(title)[:150],'company':at(comp)[:100],'description':at(desc)[:24000]})
    return result,skipped

def csv_rows(raw): return list(csv.reader(io.StringIO(raw.lstrip('\ufeff'))))

def skillset(text):
    return {s for s in SKILLS if re.search(r'(?<![\w])'+re.escape(s)+r'(?![\w])',text.lower())}

def tokens(x): return Counter(w for w in re.findall(r'[a-z][a-z0-9+#.-]{1,}',x.lower()) if w not in STOP)

def rank_resume(description,resumes):
    required=skillset(description); dt=tokens(description); results=[]
    for r in resumes:
        rt=tokens(r['text']); shared=required & skillset(r['text']); missing=required-shared
        cosine=sum(v*rt[k] for k,v in dt.items()) / max(1,math.sqrt(sum(v*v for v in dt.values())*sum(v*v for v in rt.values())))
        score=round(100*(.75*len(shared)/len(required)+.25*cosine)) if required else round(cosine*100)
        results.append({'id':r['id'],'label':r['label'],'score':score,'matched':sorted(shared),'missing':sorted(missing)})
    return sorted(results,key=lambda x:x['score'],reverse=True)

def evidence_candidates(resume, description):
    needed=skillset(description); words=tokens(description)
    lines=[x.strip(' •–-\t') for x in resume.splitlines() if 45<=len(x)<=360 and not re.search(r'@|https?://|\b\d{10}\b',x)]
    lines.sort(key=lambda x:(len(skillset(x)&needed)*5+sum(words[t] for t in set(tokens(x))),len(x)),reverse=True)
    return list(dict.fromkeys(lines))[:48]

def evidence_lines(resume, description):
    return evidence_candidates(resume, description)[:2]

def local_draft(job, resume, profile, evidence=None):
    name=profile.get('name') or '[Your name]'; intro=profile.get('intro') or 'I am interested in applying for this opportunity.'
    role=job.get('title') or 'the advertised role'; company=job.get('company') or 'your team'
    skills=sorted(skillset(job['description'])&skillset(resume['text']))[:5]
    lines=evidence_lines(resume['text'],job['description']) if evidence is None else evidence[:2]
    if skills: relevance='The role caught my attention because my resume includes experience with '+', '.join(skills)+'.'
    else: relevance='I would welcome the opportunity to apply my project experience to the work described in the listing.'
    body=f'Hello {company} team,\n\n{intro}\n\nI came across the {role} opportunity and wanted to share my application. {relevance}'
    if lines: body+='\n\nA few highlights from my resume:\n'+'\n'.join('- '+line for line in lines)
    body+='\n\nMy resume is attached.'
    for label,key in [('GitHub','github'),('Portfolio','portfolio')]:
        if profile.get(key): body+=f'\n{label}: {profile[key]}'
    body+=f'\n\nThank you for your time and consideration.\n\nBest regards,\n{name}'
    subject=f'Application for {role} – {name}'
    # Exact subject instructions are surfaced separately, rather than guessed.
    return {'subject':subject[:200],'body':body,'instructions':application_instructions(job['description'])}

def application_instructions(desc):
    return [x[:500] for x in desc.splitlines() if re.search(r'how to apply|subject line|with the subject|send your|include a|email your|attach your|application deadline|must include',x,re.I)][:8]
