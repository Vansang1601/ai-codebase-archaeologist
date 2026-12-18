"""Build a review queue for Qwen without executing source files or claiming human approval."""
import argparse
import ast
import gzip
import hashlib
import json
import random
import re
import importlib.metadata as metadata
import base64
from collections import Counter, defaultdict
from pathlib import Path

def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


PACKAGES = ("fastapi", "pydantic", "alembic", "uvicorn", "httpx", "click", "pytest",
            "anyio", "httpcore", "pydantic-settings", "h11", "websockets", "sqlalchemy")


def read_package(package):
    dist = metadata.distribution(package)
    license_id = dist.metadata.get("License-Expression") or dist.metadata.get("License")
    if license_id not in {"MIT", "BSD-3-Clause"}:
        raise ValueError(f"Review required for {package} license")
    sources = {}
    notices = {}
    for member in sorted(dist.files or []):
        notice = member.name.startswith("LICENSE")
        if member.suffix != ".py" and not notice:
            continue
        if ".." in member.parts or member.is_absolute():
            continue
        raw = member.read_binary()
        digest = base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).decode().rstrip("=")
        if not member.hash or member.hash.mode != "sha256" or digest != member.hash.value:
            raise ValueError(f"Source differs from package record: {member}")
        if notice:
            notices[str(member)] = raw.decode("utf-8")
        else:
            sources[str(member)] = raw.decode("utf-8-sig")
    if not notices or not sources:
        raise ValueError(f"Missing license or source: {package}")
    hashes = {k:sha(v) for k,v in sources.items()}
    info = dict(repo=f"https://pypi.org/project/{package}/", version=dist.version, license=license_id,
                revision=sha(json.dumps(hashes,sort_keys=True)), notices=notices, sources=hashes)
    return info, sources


def functions(sources):
    for path,text in sources.items():
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            continue
        lines = text.splitlines()
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            code = "\n".join(lines[node.lineno-1:node.end_lineno])
            if not 30 <= len(code) <= 1300 or node.end_lineno - node.lineno > 35:
                continue
            if re.search(r"(?i)password|token|secret|api.key|PRIVATE KEY|[\w.+-]+@[\w.-]+\.[a-z]+|[a-zA-Z0-9+/]{45,}", code):
                continue
            if all(isinstance(x, (ast.Pass, ast.Expr)) and not isinstance(getattr(x, "value", None), ast.Call) for x in node.body):
                continue
            yield path, node, code


def questions(fn, path):
    name = fn.name
    loc = f"{path}:{fn.lineno}-{fn.end_lineno}"
    args = ast.unparse(fn.args)
    kind = "bất đồng bộ" if isinstance(fn, ast.AsyncFunctionDef) else "đồng bộ"
    if len(args) < 240:
        yield "signature", f"Hàm {name} thuộc loại nào và khai báo tham số ra sao?", (
            f"Hàm {kind} `{name}({args})` được định nghĩa ở {loc} [E1].")
    nodes, queue = [], list(fn.body)
    while queue:
        n = queue.pop()
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        nodes.append(n)
        queue.extend(ast.iter_child_nodes(n))
    nodes.sort(key=lambda n: (getattr(n, "lineno", 0), getattr(n, "col_offset", 0)))
    calls = [n for n in nodes if isinstance(n, ast.Call) and isinstance(n.func, (ast.Name, ast.Attribute))]
    if calls:
        first = calls[0]
        target = ast.unparse(first.func)
        if len(target) < 120:
            yield "calls", f"Xét theo vị trí trong thân hàm {name}, lời gọi có tên đầu tiên nằm ở đâu?", (
                f"Ở dòng {first.lineno} có lời gọi {target} với {len(first.args)} biểu thức đối số vị trí và "
                f"{len(first.keywords)} đối số dạng từ khóa [E1]. Đây là vị trí cú pháp, chưa xác nhận thứ tự thực thi.")
    for typ, label, question, attr, phrase in [
        (ast.Assert, "assert", "Điều kiện assert đầu tiên kiểm tra gì", "test", "assert kiểm tra"),
        (ast.If, "branch", "Điều kiện if đầu tiên là gì", "test", "nhánh if xét"),
        (ast.Return, "return", "Lệnh return đầu tiên ghi biểu thức nào", "value", "return ghi"),
        (ast.Raise, "exception", "Lệnh raise đầu tiên nêu ngoại lệ nào", "exc", "raise nêu"),
        (ast.Await, "await", "Biểu thức await đầu tiên chờ gì", "value", "await chờ"),
        (ast.For, "loop", "Vòng for đầu tiên duyệt đối tượng nào", "iter", "for duyệt"),
        (ast.Assign, "assignment", "Phép gán thông thường đầu tiên lấy giá trị từ đâu", "value", "vế phải là"),
    ]:
        n = next((x for x in nodes if isinstance(x, typ)), None)
        if n and getattr(n, attr) is not None:
            value = ast.unparse(getattr(n, attr))
            if len(value) <= 170:
                yield label, f"{question} trong {name} (theo dòng mã)?", f"Tại {path}:{n.lineno}, {phrase} {value} [E1]."
    if not any(isinstance(n,(ast.Return,ast.Yield,ast.YieldFrom)) for n in nodes):
        yield "no_return", f"Có lệnh return hoặc yield trực tiếp trong thân {name} không?", (
            f"Không thấy return hay yield trong phạm vi {name} tại {loc} [E1]. Nếu kết thúc bình thường, hàm cho kết quả None.")
    if not any(isinstance(n, ast.Raise) for n in nodes) and calls:
        yield "limits", f"Có thể khẳng định hàm {name} không bao giờ phát sinh ngoại lệ không?", (
            f"Không. {loc} không có lệnh raise trực tiếp trong thân hàm. Các lời gọi bên trong vẫn có thể phát sinh ngoại lệ [E1].")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--baseline",type=Path,default=Path(__file__).parent/"dataset_final_balanced")
    args = parser.parse_args()
    excluded = set()
    for group in ("validation","test"):
        with (args.baseline / (group+".jsonl")).open(encoding="utf-8-sig") as fh:
            for line in fh:
                for e in json.loads(line)["evidence"]:
                    excluded.add(" ".join(e["content"].casefold().split()))
    manifest = {}
    pools = defaultdict(list)
    seen = set()
    rng = random.Random(633)
    for project in PACKAGES:
        info, sources = read_package(project)
        manifest[project] = info
        for path, fn, code in functions(sources):
            key = sha(" ".join(code.split()))
            if key in seen or " ".join(code.casefold().split()) in excluded:
                continue
            seen.add(key)
            questions_for_fn = list(questions(fn, path))
            rng.shuffle(questions_for_fn)
            for index, (label, question, answer) in enumerate(questions_for_fn):
                row = dict(id=sha(label + key)[:24], repository=info["repo"], commit_sha=info["revision"],
                           license=info["license"], snapshot_kind="package_sha256", version=info["version"], reviewed=False, verification="ast_candidate", task_type=label,
                           instruction=question, answer=answer,
                           evidence=[dict(path=path,line_start=fn.lineno,line_end=fn.end_lineno,content=code)])
                pools[index].append(row)
    rows = []
    for pool in pools.values():
        rng.shuffle(pool)
        rows.extend(pool)
    print("Available candidate count",len(rows))
    rows = rows[:20000]
    assert len(set(row["id"] for row in rows)) == len(rows)
    counts = Counter(row["task_type"] for row in rows)
    print("Unique source blocks", len(seen), "Types", counts)
    args.output.parent.mkdir(exist_ok=True,parents=True)
    args.output.with_name("qwen_sources.json").write_text(json.dumps(manifest, indent=2),encoding="utf8")
    with gzip.open(args.output,"wt",encoding="utf8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False)+"\n")
    if len(rows) < 20000:
        raise ValueError("Insufficient distinct candidate questions")


if __name__ == "__main__":
    main()

