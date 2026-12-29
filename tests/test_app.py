import os, tempfile, unittest, base64
from unittest.mock import patch, Mock
from email import policy
from email.parser import BytesParser
from pathlib import Path

TEMP=tempfile.TemporaryDirectory(); os.environ['GIVE_JOB_DATA']=TEMP.name
import main
import services
import pymupdf
from fastapi.testclient import TestClient

class WorkflowTest(unittest.TestCase):
    def setUp(self):
        with main.db() as c:
            for table in ['jobs','resumes','profile']: c.execute(f'DELETE FROM {table}')
        main.TOKEN.clear(); self.client=TestClient(main.app,headers={'X-Give-Job':'local'})

    def setup_resume(self):
        self.client.put('/api/profile',json={'name':'Test Candidate','intro':'I am a computer engineering student.'})
        doc=pymupdf.open(); pg=doc.new_page(); pg.insert_text((60,60),'Test Candidate\nBuilt Python RAG pipelines for research documents and LLM evaluation.\nWorked with FastAPI, SQL, and embeddings.'); raw=doc.tobytes();doc.close()
        r=self.client.post('/api/resumes',data={'label':'AI/ML'},files={'file':('test.pdf',raw,'application/pdf')});self.assertEqual(r.status_code,200,r.text)
        return self.client.get('/api/state').json()['resumes'][0]['id']

    def add(self,url='https://example.com/job',email='recruiter@example.com'):
        result=self.client.post('/api/jobs',json={'url':url,'email':email,'title':'AI Intern','company':'Example','description':'Build Python RAG workflows with LLM and SQL. Evaluate embeddings.'})
        self.assertEqual(result.status_code,200,result.text);return self.client.get('/api/state').json()['jobs'][0]['id']

    def test_full_workflow_mock_send(self):
        rid=self.setup_resume();jid=self.add();match=self.client.get(f'/api/jobs/{jid}/match').json();self.assertEqual(match[0]['id'],rid);self.assertIn('rag',match[0]['matched'])
        d=self.client.post(f'/api/jobs/{jid}/draft',json={}); self.assertEqual(d.status_code,200,d.text);self.assertIn('Test Candidate',d.json()['body'])
        self.assertEqual(self.client.post(f'/api/jobs/{jid}/send',json={'confirmed':False}).status_code,400)
        main.TOKEN.update(access_token='mock-token',expires_at=9999999999)
        reply=Mock(status_code=200);reply.json.return_value={'id':'mock-sent-id'}
        with patch('main.requests.post',return_value=reply) as send:
            r=self.client.post(f'/api/jobs/{jid}/send',json={'confirmed':True});self.assertEqual(r.status_code,200,r.text)
            msg=BytesParser(policy=policy.default).parsebytes(base64.urlsafe_b64decode(send.call_args.kwargs['json']['raw']));self.assertEqual(msg['To'],'recruiter@example.com');self.assertEqual(next(msg.iter_attachments()).get_filename(),'test.pdf')
            self.assertEqual(self.client.post(f'/api/jobs/{jid}/send',json={'confirmed':True}).status_code,409);self.assertEqual(send.call_count,1)
        self.assertEqual(self.client.post(f'/api/jobs/{jid}/status',json={'status':'replied'}).status_code,200)

    def test_duplicate_import_and_export(self):
        raw=b'LINKS,EMAIL,Company\nhttps://example.com/a,hr@example.com,Demo\nhttps://example.com/a,hr@example.com,Demo\nhttps://example.com/b,,Demo\n'
        r=self.client.post('/api/import/file',files={'file':('jobs.csv',raw,'text/csv')});self.assertEqual(r.json(),{'added':1,'duplicates':1,'skipped':1});self.assertIn('hr@example.com',self.client.get('/api/export').text)

    def test_invalid_cross_origin_and_description(self):
        r=TestClient(main.app).post('/api/jobs',json={});self.assertEqual(r.status_code,403)
        self.assertEqual(self.client.post('/api/jobs',json={'url':'javascript:alert(1)','email':'hr@example.com'}).status_code,400)
        with self.assertRaises(ValueError): services.public_url('http://127.0.0.1:8000/')
        self.assertEqual(services.sheet_csv_url('https://docs.google.com/spreadsheets/d/abc/edit#gid=5'),'https://docs.google.com/spreadsheets/d/abc/export?format=csv&gid=5')

    def test_structured_job_extraction(self):
        html='<script type="application/ld+json">{"@type":"JobPosting","title":"ML Intern","hiringOrganization":{"name":"Example"},"description":"<p>Python and ML work.</p>"}</script>'
        r=services.extract_job(html);self.assertEqual(r['title'],'ML Intern');self.assertEqual(r['company'],'Example');self.assertIn('Python',r['description'])

    def test_uncertain_send_locks_job(self):
        self.setup_resume();jid=self.add();self.client.post(f'/api/jobs/{jid}/draft',json={});main.TOKEN.update(access_token='mock',expires_at=9999999999)
        with patch('main.requests.post',side_effect=TimeoutError):
            self.assertEqual(self.client.post(f'/api/jobs/{jid}/send',json={'confirmed':True}).status_code,502)
        self.assertEqual(self.client.get('/api/state').json()['jobs'][0]['status'],'uncertain')
        self.assertEqual(self.client.post(f'/api/jobs/{jid}/send',json={'confirmed':True}).status_code,409)

if __name__=='__main__': unittest.main()
