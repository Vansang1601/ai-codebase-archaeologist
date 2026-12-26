"""Isolated live HTTP regression. Never credits static answers as AI results."""
import argparse
from io import BytesIO
import json
from secrets import token_hex
import time
from zipfile import ZipFile, ZipInfo
import httpx

FILES = {
    "README.md": "# Mực Triều\nTrạm cảng ghi nhận mực nước và cảnh báo tàu khi độ sâu dưới ngưỡng an toàn.",
    "requirements.txt": "fastapi\nuvicorn\n",
    "api.py": """from fastapi import FastAPI
from depth import clearance
app = FastAPI()

@app.get("/berths/{code}/signal")
def signal(code: str, depth_cm: int):
    return {"berth": code, "signal": clearance(depth_cm)}
""",
    "depth.py": '''def clearance(depth_cm: int):
    if depth_cm < 135:
        return "hold"
    return "clear"
''',
    "schema.sql": """CREATE TABLE berth (id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE sounding (
 id INTEGER PRIMARY KEY,
 berth_id INTEGER NOT NULL REFERENCES berth(id),
 depth_cm INTEGER NOT NULL
);
""",
}
CASES = [
    ("overview","Tổng quan dự án này phục vụ ai và làm gì?"),
    ("title","Đặt tên đề tài tiếng Việt sát nghiệp vụ của dự án."),
    ("features","Chức năng cảnh báo tàu được triển khai ở đâu?"),
    ("technology","Dự án dùng ngôn ngữ và framework nào?"),
    ("architecture","Mô tả kiến trúc hệ thống theo từng tệp."),
    ("selection","Giải thích đoạn mã đã chọn và trường hợp đúng ngưỡng."),
    ("erd","Chỉ ra khóa ngoại và quan hệ trong schema.sql."),
    ("graph","Bản đồ phụ thuộc giữa api.py và depth.py có chiều nào?"),
    ("quality","Đánh giá chất lượng kiểm tra đầu vào âm."),
    ("impact","Đổi ngưỡng trong clearance ảnh hưởng tới endpoint nào?"),
    ("followup","Còn khi bằng 135 thì sao?"),
    ("short","repo nay xai cn gi v?"),
]


def chat(client, payload):
    start=time.monotonic()
    with client.stream("POST","/api/chat",json={**payload,"stream":True}) as resp:
        resp.raise_for_status()
        assert resp.headers["content-type"].startswith("text/event-stream")
        event=""
        for line in resp.iter_lines():
            if line.startswith("event:"):
                event=line[6:].strip()
            elif line.startswith("data:") and event=="done":
                return dict(json.loads(line[5:]),elapsed=round(time.monotonic()-start,2))
    raise ValueError("Missing done event")


def run(client, variant):
    health=client.get("/api/llm/health").raise_for_status().json()
    print("health",health["model"],health["available"],flush=True)
    if variant:
        assert health["available"] and health["model"]=="archaeologist:"+variant
        assert health["provider"]=="openai_compatible"
        base=health["base_url"].removesuffix("/v1")
        assert base=="http://127.0.0.1:"+{"base":"11436","final-633":"11437","upgrade":"11438"}[variant]
        loaded=client.get(base+"/lora-adapters").raise_for_status().json()
        if variant=="base":
            assert loaded==[]
        else:
            name="adapter-upgrade.gguf" if variant=="upgrade" else "adapter-final.gguf"
            assert len(loaded)==1 and loaded[0]["path"].endswith(name) and loaded[0]["scale"]==1
    account=client.post("/api/auth/register",json={"email":token_hex(10)+"@example.com",
        "name":"Archie regression","password":token_hex(20)}).raise_for_status().json()
    client.headers["Authorization"]="Bearer "+account["access_token"]
    buf=BytesIO()
    with ZipFile(buf,"w") as z:
        for path,data in FILES.items():
            # Keep the ZIP byte-identical when evaluating the next variant.
            z.writestr(ZipInfo(path),data)
    upload=client.post("/api/repos/upload-zip",files={"file":("harbor-depth.zip",buf.getvalue(),"application/zip")},
                       data={"name":"harbor-depth"}).raise_for_status().json()
    repo=upload["repository_id"]
    url="/api/repos/"+repo
    sha=client.get(url).raise_for_status().json()["snapshot"]["commit_sha"]
    scope={"commit_sha":sha}
    print("snapshot",sha)
    for path in ("analysis","graph","erd","findings","summary"):
        result=client.get(url+"/"+path,params={**scope,"sha":sha,"lang":"vi"}).raise_for_status().json()
        print(path, list(result)[:10] if isinstance(result,dict) else len(result))
        if path=="graph":
            assert any(e["source"]=="api.py" and e["target"]=="depth.py" for e in result["edges"])
            print("edges",str(result.get("edges"))[:320])
        if path=="erd":
            assert any(e["id"]=="sounding.berth_id->berth.id" and e["line_start"]==4 for e in result["relations"])
            print("relations",str(result.get("relations"))[:320])
    impact=client.post(url+"/impact",json={**scope,"target_path":"depth.py"}).raise_for_status().json()
    print("impact",str(impact)[:320])
    assert "api.py" in impact["affected"]
    assert client.get(url+"/analysis",params={"commit_sha":"e"*40}).status_code==404
    common={**scope,"project_id":repo,"locale":"vi"}
    for query,tab in (("Mở lộ trình đọc mã","reading"),("Mở kiến trúc hệ thống","architecture"),("Mở ghi chú","handoff"),
                      ("Mở sơ đồ phụ thuộc","dependencies"),("Mở ERD","erd"),("Mở depth.py","source")):
        answer=chat(client,{**common,"message":query})
        action=answer.get("navigation_action") or {}
        print(query,action)
        assert answer.get("auto_navigate") and action.get("target",action.get("kind"))==tab
        if tab in ("reading","architecture","handoff","source"):
            assert action["repository_id"]==repo and action["commit_sha"]==sha
    history=[]
    for case,q in CASES:
        if not variant and case!="selection":
            continue
        request={**common,"message":q,"mode":"repo"}
        if case=="selection":
            request["selection"]={"path":"depth.py","line_start":2,"line_end":3,
                "start_column":0,"end_column":len(FILES["depth.py"].splitlines()[2]),
                "selected_text":"\n".join(FILES["depth.py"].splitlines()[1:3])}
        if case=="followup":
            request["history"]=history
        answer=chat(client,request)
        print(case,json.dumps(answer,ensure_ascii=False),flush=True)
        assert answer.get("commit_sha")==sha
        for block in answer["evidence"]:
            assert block["commit_sha"]==sha
            assert 1<=block["line_start"]<=block["line_end"]<=len(FILES[block["path"]].splitlines())
        if variant and (answer["mode"]!="ai" or answer.get("warning")):
            print("Excluded from AI comparison",case)
        if not health["available"]:
            assert not answer["grounded"] and answer.get("warning")
        history=[{"role":"user","content":q},{"role":"assistant","content":answer["answer"][:650]}]


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--model",choices=["base","final-633","upgrade"])
    with httpx.Client(base_url="http://127.0.0.1:3100",timeout=250,trust_env=False) as client:
        run(client,parser.parse_args().model)
