"""Run in the project's test PostgreSQL environment, never a production database."""
from uuid import uuid4
from test_auth import client, _make_user, _auth_header, _setup_db  # reuse repository fixtures
from app.database import SessionLocal
from app.models import Repository, ChatMessage


def test_private_repo_rejects_guest_and_foreign_tenant():
    a=_make_user('upgrade-a@example.com');b=_make_user('upgrade-b@example.com')
    tag=uuid4().hex
    with SessionLocal() as db:
        repo=Repository(canonical_url=f'https://github.com/testowner/{tag}.git',owner='testowner',name=tag,tenant_id=a['tenant_id']);db.add(repo);db.commit();db.refresh(repo);rid=repo.id
    # Clear any cookies set by the registration helper so guest request is truly anonymous.
    client.cookies.clear()
    assert client.get(f'/api/repos/{rid}').status_code in (401,403)
    assert client.get(f'/api/repos/{rid}',headers=_auth_header(b['access_token'])).status_code==403
    assert client.get(f'/api/repos/{rid}',headers=_auth_header(a['access_token'])).status_code==200
    assert client.delete(f'/api/repos/{rid}').status_code in (401,403)


def test_chat_history_is_user_scoped():
    a=_make_user('upgrade-chat-a@example.com');b=_make_user('upgrade-chat-b@example.com');tag=uuid4().hex
    with SessionLocal() as db:
        db.add(ChatMessage(project_id='general',user_id=a['user_id'],role='user',intent='general',content=tag));db.commit()
    client.cookies.clear()
    assert client.get('/api/chat/history/general').json()['messages']==[]
    assert tag not in str(client.get('/api/chat/history/general',headers=_auth_header(b['access_token'])).json())
    assert client.delete('/api/chat/history/general',headers=_auth_header(b['access_token'])).status_code==200
    assert tag in str(client.get('/api/chat/history/general',headers=_auth_header(a['access_token'])).json())


def test_zip_requires_signin():
    client.cookies.clear()
    assert client.post('/api/repos/upload-zip',content=b'not a zip').status_code==401
