from __future__ import annotations
import json,uuid
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.database import Base,engine,SessionLocal
from app.models import Repository,Snapshot,CodeFile,Symbol
from app.research_data import eligible,describe,evidence,make_candidate
from app.website_agent import route_question
from app.semantic import pack,unpack
from app.intelligence import Candidate,rank_candidates
from test_auth import _make_user,_auth_header

@pytest.fixture(autouse=True)
def setup():Base.metadata.create_all(bind=engine)

def test_secret_and_description_filter():
    assert describe('README.md') and describe('docs/usage.rst') and not describe('src/app.py')
    assert not eligible('.env','abc') and not eligible('app.py','api_key = "secret-password-123"')
    assert eligible('app.py','def foo(): pass')
    with pytest.raises(ValueError):evidence('x.py','line',1,3)

def test_semantic_space_isolation():
    row=json.dumps(pack([1.0],[0.,1.],'bge-m3'))
    assert unpack(row,'bge-m3')==([1.0],[0.,1.])
    assert unpack(row,'different')==([1.0],None)
    assert unpack('[1.0]','bge-m3')==([1.0],None)
    candidate=Candidate('x','a.py','unrelated','content',.90)
    assert not rank_candidates('authentication',[candidate])
    assert rank_candidates('authentication',[candidate],semantic=True)[0].id=='x'

@pytest.mark.parametrize('question,mode,has_repo,signed,target',[
    ('Tôi muốn xuất báo cáo','auto',True,True,'report'),('Mở thư viện','auto',False,False,'login'),('Mở Change Lab','auto',False,True,'home'),('Hướng dẫn train AI','auto',True,True,'research'),('open git history','auto',True,True,'timeline'),('Mở API evidence','repo',True,True,None),('Sửa code tác động đến đâu','auto',True,True,None)])
def test_router(question,mode,has_repo,signed,target):
    result=route_question(question,mode,has_repo,signed)
    assert (result['action'] if result else None)==target

def seed_repo(tenant,tag):
    with SessionLocal() as db:
        r=Repository(owner='sample',name=tag,canonical_url=f'https://github.com/sample/{tag}.git',tenant_id=tenant);db.add(r);db.flush()
        s=Snapshot(repository_id=r.id,commit_sha='a'*40,status='ready',file_count=2,symbol_count=1);db.add(s);db.flush()
        src=CodeFile(snapshot_id=s.id,path='src/calculator.py',content='def add(a,b):\n    return a+b\n',content_hash='a',line_count=2,language='python');doc=CodeFile(snapshot_id=s.id,path='README.md',content='# Calculator\nAdds two numbers.\n',content_hash='b',line_count=2,language='markdown');db.add_all([src,doc]);db.flush();db.add(Symbol(file_id=src.id,snapshot_id=s.id,name='add',qualified_name='add',kind='function',line_start=1,line_end=2));db.commit();return r.id

def test_research_api_pair_and_tenant():
    a=_make_user('research-a@example.com');b=_make_user('research-b@example.com');client=TestClient(app);client.cookies.clear()
    ids=[seed_repo(a['tenant_id'],uuid.uuid4().hex) for _ in range(2)]
    for n,rid in enumerate(ids):
        path=f'/api/research/{rid}/candidates';params={'commit_sha':'a'*40,'project_name':f'Study {n}'}
        assert client.get(path,params=params).status_code==401
        assert client.get(path,params=params,headers=_auth_header(b['access_token'])).status_code==403
        resp=client.get(path,params=params,headers=_auth_header(a['access_token']));assert resp.status_code==200,resp.text
        row=resp.json()['candidates'][0];assert row['input']['source_code']['content']=='def add(a,b):\n    return a+b';assert row['input']['description']['path']=='README.md';assert not row['reviewed'] and row['answer']==''
        assert client.get(path,params={**params,'commit_sha':'b'*40},headers=_auth_header(a['access_token'])).status_code==409
    r=client.post('/api/chat',json={'message':'Mở Change Lab','project_id':ids[0],'stream':False},headers=_auth_header(a['access_token']));assert r.status_code==200 and r.json()['action']=='discovery'
    r=client.post('/api/chat',json={'message':'Mở thư viện','stream':False});assert r.status_code==200 and r.json()['action']=='login'
