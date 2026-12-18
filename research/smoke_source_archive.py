"""Measure a real ZIP through the local website using a dedicated test tenant."""
import argparse
import json
from pathlib import Path
import time
from urllib.request import Request, build_opener
from urllib.error import HTTPError
from uuid import uuid4


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--port", default=3000, type=int)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--legacy", action="store_true", help="Measure the original synchronous ZIP endpoint")
    parser.add_argument("--expected-tables", type=int)
    parser.add_argument("--expected-relations", type=int)
    args = parser.parse_args()
    base = f"http://127.0.0.1:{args.port}"
    opener = build_opener()
    token = None

    def call(path, method="GET", data=None):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        if data is not None:
            if isinstance(data, bytes):
                headers["Content-Type"] = "application/octet-stream"
            else:
                headers["Content-Type"] = "application/json"
                data = json.dumps(data).encode()
        with opener.open(Request(base + path, data=data, method=method, headers=headers), timeout=150) as response:
            return json.load(response)

    account = call("/api/auth/register", "POST", {
        "name": "Archive smoke test", "email": f"archive-smoke-{uuid4().hex}@example.com",
        "password": uuid4().hex,
    })
    token = account["access_token"]
    size = args.archive.stat().st_size
    start = time.perf_counter()
    if args.legacy:
        with args.archive.open("rb") as source:
            request = Request(base + "/api/repos/upload-zip", source.read(), method="POST", headers={
                "Authorization": f"Bearer {token}", "Content-Type": "application/octet-stream",
                "X-Filename": args.archive.name,
            })
        with opener.open(request, timeout=300) as response:
            state = json.load(response)
        result = {"archive_bytes": size, "upload_and_index_response_seconds": round(time.perf_counter() - start, 3),
                  "files": state.get("file_count"), "symbols": state.get("symbol_count")}
        args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result))
        return
    state = call("/api/source-uploads", "POST", {"filename": args.archive.name, "size_bytes": size})
    path = "/api/source-uploads/" + state["upload_id"]
    with args.archive.open("rb") as source:
        while chunk := source.read(4 * 1024 * 1024):
            offset = state["received"]
            state = call(f"{path}/parts/{offset}", "PUT", chunk)
            if offset == 0:
                opener = build_opener()
                assert call(path)["received"] == len(chunk)
    transferred = time.perf_counter()
    state = call(path + "/complete", "POST")
    submitted = time.perf_counter()
    assert call(path + "/complete", "POST")["job_id"] == state["job_id"]
    chat_start = time.perf_counter()
    repo, job = state["repository_id"], state["job_id"]
    hello = call("/api/chat", "POST", {"project_id": repo, "message": "hi", "locale": "en", "stream": False})
    assert hello["answer"].startswith("Hi!")
    chat_seconds = time.perf_counter() - chat_start
    phases = []
    while time.perf_counter() - submitted < 300:
        status = call(f"/api/jobs/{job}")
        phase = status["phase"]
        if not phases or phase != phases[-1]:
            phases.append(phase)
        if status["status"] in ("completed", "failed", "cancelled"):
            break
        time.sleep(1)
    result = {"archive_bytes": size, "transfer_seconds": round(transferred - start, 3),
              "finalize_seconds": round(submitted - transferred, 3), "hello_seconds": round(chat_seconds, 3),
              "analysis_elapsed_seconds": status.get("elapsed_seconds"),
              "analysis_observed_seconds": round(time.perf_counter() - submitted, 3),
              "status": status["status"], "phases": phases,
              "logs": status.get("logs"), "files_processed": status.get("files_processed"),
              "files_total": status.get("files_total"), "error": status.get("error"),
              "repository_id": repo, "job_id": job}
    if status["status"] == "completed":
        for suffix in ("summary", "erd"):
            t0 = time.perf_counter()
            try:
                response = call(f"/api/repos/{repo}/{suffix}")
            except HTTPError as exc:
                result[f"{suffix}_http_status"] = exc.code
                result[f"{suffix}_seconds"] = round(time.perf_counter() - t0, 3)
                continue
            result[f"{suffix}_seconds"] = round(time.perf_counter() - t0, 3)
            if suffix == "erd":
                result["erd_stats"] = response.get("stats")
                result["query_observed_tables"] = len(response.get("observed_tables", []))
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    if status["status"] != "completed":
        raise SystemExit(1)
    for key, expected in (("table_count", args.expected_tables), ("relation_count", args.expected_relations)):
        if expected is not None and (result.get("erd_stats") or {}).get(key) != expected:
            raise SystemExit(f"{key} did not match the fixture schema")


if __name__ == "__main__":
    main()
