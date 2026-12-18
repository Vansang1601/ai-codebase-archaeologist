from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile
from uuid import uuid4

from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Snapshot
from test_auth import _auth_header, _make_user


def test_archive_upload_replay_resume_tenant_and_chat_status():
    Base.metadata.create_all(bind=engine)
    owner = _auth_header(_make_user(f"upload-{uuid4().hex}@example.com")["access_token"])
    other = _auth_header(_make_user(f"upload-{uuid4().hex}@example.com")["access_token"])
    buf = BytesIO()
    with ZipFile(buf, "w") as archive:
        archive.writestr("service/app.py", "def books():\n    return []\n")
    data = buf.getvalue()
    client = TestClient(app)
    started = client.post("/api/source-uploads", headers=owner,
                          json={"filename": "service.zip", "size_bytes": len(data)})
    assert started.status_code == 200, started.text
    url = "/api/source-uploads/" + started.json()["upload_id"]
    assert client.get(url, headers=other).status_code == 404
    assert client.post(url + "/complete", headers=owner).status_code == 409
    assert client.put(url + "/parts/0", headers=owner, content=data[:20]).json()["received"] == 20
    resumed = TestClient(app)
    assert resumed.get(url, headers=owner).json()["received"] == 20
    assert resumed.put(url + "/parts/0", headers=owner, content=data[:20]).json()["received"] == 20
    assert resumed.put(url + "/parts/0", headers=owner, content=b"changed").status_code == 409
    assert resumed.put(url + "/parts/20", headers=owner, content=data[20:]).json()["received"] == len(data)
    complete = resumed.post(url + "/complete", headers=owner)
    assert complete.status_code == 200, complete.text
    job = complete.json()
    assert job["job_id"] and job["repository_id"]
    assert resumed.post(url + "/complete", headers=owner).json() == job
    with SessionLocal() as db:
        snapshot = db.query(Snapshot).filter_by(repository_id=job["repository_id"]).one()
        assert snapshot.commit_sha == sha256(data).hexdigest() and snapshot.status == "building"
    params = {"project_id": job["repository_id"], "commit_sha": sha256(data).hexdigest(), "stream": False, "locale": "en"}
    hi = resumed.post("/api/chat", headers=owner, json={**params, "message": "hi"})
    assert hi.status_code == 200 and hi.json()["answer"].startswith("Hi!")
    pending = resumed.post("/api/chat", headers=owner, json={**params, "message": "cn"})
    assert pending.status_code == 200 and "queued" in pending.json()["answer"]
    assert resumed.post("/api/chat", headers=other, json={**params, "message": "hi"}).status_code == 403
