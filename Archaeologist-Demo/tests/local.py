"""Smoke tests against a stub model. No model weights required."""
from pathlib import Path
import sys,os,threading,unittest,json,http.client,subprocess,zipfile,asyncio
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import chay
class Stub(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def answer(self,obj):
        b=json.dumps(obj).encode()
        self.send_response(200);self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
    def do_GET(self):
        assert self.path=='/v1/models'
        self.answer({'data':[{'id':'Test stub'}]})
    def do_POST(self):
        assert self.path=='/v1/chat/completions'
        data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.prompt=json.loads(data['messages'][-1]['content'])
        key='[E999]' if self.server.prompt['question']=='bad' else '[E1]'
        self.answer({'choices':[{'message':{'content':'Test reply '+key}}]})
def start(cls):
    h=ThreadingHTTPServer(('127.0.0.1',0),cls)
    threading.Thread(target=h.serve_forever,daemon=True).start()
    return h
class Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stub=start(Stub);cls.web=start(chay.Handler)
        cls.web.model_port=cls.stub.server_port
        cls.url='http://127.0.0.1:'+str(cls.web.server_port)
    @classmethod
    def tearDownClass(cls):
        for h in [cls.web,cls.stub]:h.shutdown();h.server_close()
    def exchange(self,path='/',payload=None,origin=None):
        c=http.client.HTTPConnection('127.0.0.1',self.web.server_port,timeout=5)
        try:
            hs={'Content-Type':'application/json','X-Archie':'local','Origin':origin or self.url}
            c.request('GET' if payload is None else 'POST',path,None if payload is None else json.dumps(payload).encode(),hs)
            response=c.getresponse();return response.status,response.read()
        finally:c.close()
    def test_web(self):self.assertIn(b'Archaeologist',self.exchange()[1])
    def test_no_files(self):self.assertEqual(self.exchange('/training/model.json')[0],404)
    def test_health(self):self.assertEqual(json.loads(self.exchange('/model')[1])['name'],'Test stub')
    def test_no_model(self):
        port=self.web.model_port
        try:
            self.web.model_port=0
            self.assertEqual(self.exchange('/ask',{})[0],503)
        finally:self.web.model_port=port
    def test_bad_input(self):self.assertEqual(self.exchange('/ask',{})[0],400)
    def test_origin(self):self.assertEqual(self.exchange('/ask',{},'http://invalid.test')[0],403)
    def test_citations(self):
        data={'question':'explain','evidence':[{'path':'src/x.py','lo':1,'hi':2,'text':'password = "PRIVATE"\nprint(x)'}]}
        self.assertEqual(json.loads(self.exchange('/ask',data)[1])['ids'],[1])
        self.assertNotIn("PRIVATE",str(self.stub.prompt))
        data['question']='bad'
        self.assertEqual(self.exchange('/ask',data)[0],502)
    def test_sample(self):
        # Check only SQL packaged inside our own fixed classroom and shop fixtures.
        import sqlite3
        with zipfile.ZipFile(ROOT/'mau'/'Goc-sach.zip') as z:
            db=sqlite3.connect(':memory:')
            db.executescript(z.read('schema.sql').decode())
            self.assertEqual(db.execute('SELECT COUNT(*) FROM products').fetchone(),(2,))
            db.close()
        with zipfile.ZipFile(ROOT/'mau'/'Lop-hoc.zip') as z:
            db=sqlite3.connect(':memory:')
            db.executescript(z.read('backend/schema.sql').decode())
            self.assertEqual(db.execute('SELECT c.capacity-count(s.id) FROM classes c LEFT JOIN students s ON c.id=s.class_id WHERE c.id=1 GROUP BY c.id').fetchone(),(35,))
            db.close()
    @unittest.skipUnless(os.environ.get('MOCK_BROWSER'),'Set MOCK_BROWSER=1 if Playwright and Chromium are installed.')
    def test_browser(self):subprocess.run(['node','tests/gui.cjs'],cwd=ROOT,check=True,env={**os.environ,'ARCH_URL':self.url+'/','MOCK':'1'})
if __name__=='__main__':unittest.main(verbosity=2)
