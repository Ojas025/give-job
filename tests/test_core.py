"""Offline business-logic tests, without binding a network socket."""
import base64, os, tempfile, unittest
from pathlib import Path
from email import policy
from email.parser import BytesParser
from unittest.mock import Mock, patch

TEMP=tempfile.TemporaryDirectory(); os.environ['GIVE_JOB_DATA']=TEMP.name
import main
import services
from fastapi import HTTPException
import pymupdf

class CoreTests(unittest.TestCase):
    def setUp(self):
        with main.db() as c:
            for table in ['jobs','profile','resumes']: c.execute(f'DELETE FROM {table}')
        main.TOKEN.clear()

    def seed(self):
        main.update_profile(main.Profile(name='Test Candidate',intro='Computer engineering student.'))
        doc=pymupdf.open(); page=doc.new_page(); page.insert_text((50,50),'Built Python RAG pipelines for research documents using LLM evaluation.\nWorked with SQL and FastAPI.'); raw=doc.tobytes(); doc.close()
        path=Path(TEMP.name)/'fake.pdf'; path.write_bytes(raw)
        with pymupdf.open(stream=raw,filetype='pdf') as pdf: parsed='\n'.join(p.get_text() for p in pdf)
        with main.db() as c: c.execute('INSERT INTO resumes(label,filename,path,text) VALUES(?,?,?,?)',('AI/ML','fake.pdf',str(path),parsed))
        main.add_job(main.JobInput(url='https://example.com/job',email='hr@example.com',title='AI Intern',company='Example',description='Build Python RAG workflows with LLM and SQL.'))
        return main.state()['jobs'][0]['id']

    def test_matching_drafting_and_confirmed_send(self):
        jid=self.seed(); matches=main.matching(jid); self.assertIn('rag',matches[0]['matched']); d=main.generate(jid,main.DraftInput()); self.assertIn('Test Candidate',d['body']); self.assertIn('Python',d['body']); self.assertEqual(main.state()['jobs'][0]['status'],'draft')
        with self.assertRaises(HTTPException): main.send(jid,main.ConfirmSend(confirmed=False))
        main.TOKEN.update(access_token='mock',expires_at=9999999999); result=Mock(status_code=200);result.json.return_value={'id':'mock-id'}
        with patch('main.requests.post',return_value=result) as mock:
            self.assertEqual(main.send(jid,main.ConfirmSend(confirmed=True)),{'id':'mock-id'}); msg=BytesParser(policy=policy.default).parsebytes(base64.urlsafe_b64decode(mock.call_args.kwargs['json']['raw']));self.assertEqual(msg['To'],'hr@example.com');self.assertEqual(next(msg.iter_attachments()).get_filename(),'fake.pdf')
            with self.assertRaises(HTTPException): main.send(jid,main.ConfirmSend(confirmed=True))
            self.assertEqual(mock.call_count,1)
        main.set_status(jid,main.StatusInput(status='replied'));self.assertEqual(main.state()['jobs'][0]['status'],'replied')

    def test_csv_import_and_duplicate(self):
        rows,skipped=services.parse_rows(services.csv_rows('LINKS,EMAIL\nhttps://example.com/a,hr@example.com\nhttps://example.com/a,hr@example.com\nhttps://example.com/b,\n')); self.assertEqual(skipped,1); self.assertEqual(main.save_jobs(rows),{'added':1,'duplicates':1})

    def test_structured_extract(self):
        doc='<script type="application/ld+json">{"@type":"JobPosting","title":"AI Intern","hiringOrganization":{"name":"Example"},"description":"<p>Python and ML.</p>"}</script>'
        result=services.extract_job(doc);self.assertEqual(result['title'],'AI Intern');self.assertEqual(result['company'],'Example');self.assertIn('Python',result['description'])

    def test_uncertain_outcome(self):
        jid=self.seed();main.generate(jid,main.DraftInput());main.TOKEN.update(access_token='mock',expires_at=9999999999)
        with patch('main.requests.post',side_effect=TimeoutError):
            with self.assertRaises(HTTPException): main.send(jid,main.ConfirmSend(confirmed=True))
        self.assertEqual(main.state()['jobs'][0]['status'],'uncertain')
        with self.assertRaises(HTTPException): main.send(jid,main.ConfirmSend(confirmed=True))

    def test_sheet_link(self):
        self.assertEqual(services.sheet_csv_url('https://docs.google.com/spreadsheets/d/abc/edit#gid=5'),'https://docs.google.com/spreadsheets/d/abc/export?format=csv&gid=5')

if __name__=='__main__': unittest.main()
