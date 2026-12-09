"""Authenticated, read-only dataset preparation using existing indexed snapshots."""
from __future__ import annotations
import hashlib
import random
import re
from pathlib import PurePosixPath
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session
from .auth import get_current_user, get_current_user_optional
from .auth_models import User
from .database import get_db
from .hardening import repo_access
from .models import Repository, Snapshot, CodeFile, Symbol, Dependency, CommitRecord, Finding
from .research_data import (
    eligible,
    describe,
    evidence,
    make_candidate,
    make_adversarial_candidates,
    compute_dataset_stats,
)

router = APIRouter(prefix="/api/research", tags=["research"])


@router.get("/{repo_id}/candidates")
def candidates(
    repo_id: str,
    commit_sha: str,
    project_name: str = Query(min_length=1, max_length=120),
    limit: int = Query(default=40, ge=1, le=200),
    include_adversarial: bool = Query(default=True),
    task_focus: str = Query(default="code_and_description"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    repo = db.get(Repository, repo_id)
    if not repo or repo.deleted_at:
        raise HTTPException(404, "Repository not found")
    repo_access(repo, user)
    snap = db.scalar(
        select(Snapshot).where(Snapshot.repository_id == repo.id, Snapshot.commit_sha == commit_sha, Snapshot.status == "ready")
    )
    if not snap:
        raise HTTPException(409, "Complete repository analysis first")

    docs = []
    licenses = []
    paths = []
    for path in db.scalars(select(CodeFile.path).where(CodeFile.snapshot_id == snap.id).order_by(CodeFile.path)):
        if describe(path):
            paths.append(path)
        if PurePosixPath(path.lower()).name.startswith(("license", "copying")):
            licenses.append(path)
    paths.sort(key=lambda p: (not PurePosixPath(p.lower()).name.startswith("readme"), len(PurePosixPath(p).parts), p))
    for path in paths[:40]:
        content = db.scalar(select(CodeFile.content).where(CodeFile.snapshot_id == snap.id, CodeFile.path == path)) or ""
        if content.strip() and eligible(path, content):
            docs.append(evidence(path, content, 1, min(28, len(content.splitlines()))))
    if not docs:
        raise HTTPException(422, "No readable description (README/docs) in indexed snapshot")

    rows = db.execute(
        select(Symbol, CodeFile.path, CodeFile.content)
        .join(CodeFile, Symbol.file_id == CodeFile.id)
        .where(Symbol.snapshot_id == snap.id, CodeFile.snapshot_id == snap.id)
        .order_by(CodeFile.path, Symbol.line_start)
        .limit(limit * 8)
    ).all()

    result = []
    seen = set()
    first_pair = None
    for sym, path, content in rows:
        if path in seen or not eligible(path, content) or describe(path):
            continue
        lines = content.splitlines()
        a = sym.line_start
        b = sym.line_end
        if not 1 <= a <= b <= len(lines) or b - a > 100:
            continue
        code = evidence(path, content, a, b)
        if len(code["content"]) > 12000:
            continue
        result.append(make_candidate(repo.canonical_url, snap.commit_sha, project_name, code, docs[0], sym.qualified_name))
        if first_pair is None:
            first_pair = (code, docs[0], sym.qualified_name)
        seen.add(path)
        if len(result) >= limit:
            break

    if include_adversarial and first_pair is not None:
        code0, doc0, sym0 = first_pair
        result.extend(make_adversarial_candidates(repo.canonical_url, snap.commit_sha, project_name, code0, doc0, sym0))

    if task_focus == "multi_task" and result:
        task_templates = [
            (
                "onboarding",
                "Đóng vai kỹ sư hướng dẫn tiếp quản tệp mã nguồn này trong 5 phút. Giải thích vai trò của tệp trong kiến trúc chung và cách nó kết nối với tài liệu dự án. Trích dẫn [E1], [E2].",
            ),
            (
                "flow",
                "Phân tích luồng thực thi hoặc tương tác chính đi qua đoạn mã này dựa trên mã nguồn [E1] và ngữ cảnh dự án [E2]. Trích dẫn [E1], [E2].",
            ),
            (
                "impact",
                "Đánh giá rủi ro và các điểm cần kiểm thử hồi quy nếu chỉnh sửa đoạn mã trong [E1]. Đối chiếu với mô tả ở [E2] và trích dẫn [E1], [E2].",
            ),
            (
                "security_review",
                "Rà soát độ an toàn và chất lượng kỹ thuật của đoạn mã [E1] (xác thực, xử lý đầu vào, lỗi tiềm ẩn) dựa trên bằng chứng [E1] và [E2].",
            ),
        ]
        base_samples = [r for r in result if r.get("task_type") == "code_and_description"][:4]
        for idx, (t_type, t_instr) in enumerate(task_templates):
            sample = base_samples[idx % len(base_samples)]
            ev_list = sample.get("evidence") or []
            if len(ev_list) >= 2:
                result.append(
                    make_candidate(
                        repo.canonical_url,
                        snap.commit_sha,
                        project_name,
                        ev_list[0],
                        ev_list[1],
                        sample.get("group", "module"),
                        task_type=t_type,
                        instruction=t_instr,
                    )
                )

    return {
        "repository": repo.canonical_url,
        "project_name": project_name,
        "commit_sha": snap.commit_sha,
        "description_files": [d["path"] for d in docs],
        "license_files": licenses,
        "candidates": result,
        "stats": compute_dataset_stats(result),
        "notice": "Candidates only. Review source/description alignment, license and secret content before export.",
    }


@router.post("/split-preview")
async def split_preview(request: Request, user: User = Depends(get_current_user)):
    """Validate reviewed two-repo rows and split into disjoint train/validation/test by repo+file."""
    body = await request.json()
    rows = body.get("rows") if isinstance(body, dict) else None
    if not isinstance(rows, list) or not rows:
        raise HTTPException(422, "Provide a non-empty list of reviewed rows")

    groups: dict[str, dict[str, list[dict]]] = {}
    seen_exact: set[str] = set()
    seen_norm: set[str] = set()
    for r in rows:
        if not isinstance(r, dict):
            raise HTTPException(422, "Invalid row format")
        if r.get("reviewed") is not True or not str(r.get("license") or "").strip():
            raise HTTPException(422, "All exported rows must be reviewed and have a verified license")
        ev = r.get("evidence") or []
        if not isinstance(ev, list) or len(ev) < 2:
            raise HTTPException(422, "Each row must have [source_code, description] evidence")
        src, doc = ev[0], ev[1]
        if not eligible(src.get("path", ""), src.get("content", "")) or not eligible(doc.get("path", ""), doc.get("content", "")):
            raise HTTPException(422, "Potential secret or excluded path in evidence")
        cites = [int(i) for i in re.findall(r"\[E(\d+)\]", str(r.get("answer") or ""))]
        if not cites or any(i < 1 or i > len(ev) for i in cites):
            raise HTTPException(422, f"Invalid citations in row {r.get('id', '')}")
        key = hashlib.sha256(src["content"].encode("utf-8", errors="replace")).hexdigest()
        nkey = hashlib.sha256(re.sub(r"\s+", " ", src["content"].strip()).encode("utf-8", errors="replace")).hexdigest()
        if key in seen_exact or nkey in seen_norm:
            continue
        seen_exact.add(key)
        seen_norm.add(nkey)
        repo_key = str(r.get("repository") or "").lower().removesuffix(".git")
        groups.setdefault(repo_key, {}).setdefault(src["path"], []).append(r)

    if len(groups) != 2:
        raise HTTPException(422, "Exactly two reviewed repositories are required")

    splits: dict[str, list[dict]] = {"train": [], "validation": [], "test": []}
    for repo_key, files in groups.items():
        paths = sorted(files)
        if len(paths) < 3:
            raise HTTPException(422, f"Need at least 3 distinct reviewed source files for {repo_key}")
        random.Random(42).shuffle(paths)
        n = max(1, round(len(paths) * 0.15))
        for i, path in enumerate(paths):
            bucket = "test" if i < n else "validation" if i < 2 * n else "train"
            splits[bucket].extend(files[path])

    return {
        "splits": splits,
        "stats": {
            "total": compute_dataset_stats(sum(splits.values(), [])),
            "train": compute_dataset_stats(splits["train"]),
            "validation": compute_dataset_stats(splits["validation"]),
            "test": compute_dataset_stats(splits["test"]),
        },
    }


@router.get("/deep-audit/{repo_id}")
def deep_codebase_audit(
    repo_id: str,
    lang: str = Query(default="vi"),
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    """Deep quantitative software architecture & risk research audit from real indexed snapshot data."""
    repo = db.get(Repository, repo_id)
    if not repo or repo.deleted_at:
        raise HTTPException(404, "Repository not found")
    repo_access(repo, user)
    snap = db.scalar(
        select(Snapshot)
        .where(Snapshot.repository_id == repo.id, Snapshot.status == "ready")
        .order_by(Snapshot.created_at.desc())
        .limit(1)
    )
    if not snap:
        raise HTTPException(409, "Repository snapshot is not ready yet")

    vi = lang != "en"
    files = list(db.scalars(select(CodeFile).where(CodeFile.snapshot_id == snap.id)).all())
    symbols = list(db.scalars(select(Symbol).where(Symbol.snapshot_id == snap.id)).all())
    deps = list(db.scalars(select(Dependency).where(Dependency.snapshot_id == snap.id)).all())
    commits = list(
        db.scalars(
            select(CommitRecord)
            .where(CommitRecord.repository_id == repo.id)
            .order_by(CommitRecord.committed_at.desc().nullslast())
            .limit(200)
        ).all()
    )
    findings = list(db.scalars(select(Finding).where(Finding.snapshot_id == snap.id).limit(80)).all())

    total_files = max(1, len(files))
    total_lines = sum(f.line_count or 0 for f in files)
    avg_lines = round(total_lines / total_files, 1)

    # Symbol counts per file
    sym_counts: dict[str, int] = {}
    for s in symbols:
        p = s.qualified_name.split(":")[0] if ":" in s.qualified_name else ""
        if p:
            sym_counts[p] = sym_counts.get(p, 0) + 1

    # Dependency graph metrics: fan-in (blast radius) & fan-out (coupling)
    fan_in: dict[str, set[str]] = {}
    fan_out: dict[str, set[str]] = {}
    adj: dict[str, set[str]] = {}
    for d in deps:
        if d.source_path == d.target_path:
            continue
        fan_out.setdefault(d.source_path, set()).add(d.target_path)
        fan_in.setdefault(d.target_path, set()).add(d.source_path)
        adj.setdefault(d.source_path, set()).add(d.target_path)

    # Detect real circular dependencies (length 2 and length 3 cycles)
    cycles: list[list[str]] = []
    seen_cycle_keys: set[tuple[str, ...]] = set()
    for a, nbrs in adj.items():
        for b in nbrs:
            if a in adj.get(b, set()):
                key = tuple(sorted((a, b)))
                if key not in seen_cycle_keys:
                    seen_cycle_keys.add(key)
                    cycles.append([a, b, a])
            else:
                for c in adj.get(b, set()):
                    if c != a and a in adj.get(c, set()):
                        key = tuple(sorted((a, b, c)))
                        if key not in seen_cycle_keys:
                            seen_cycle_keys.add(key)
                            cycles.append([a, b, c, a])
            if len(cycles) >= 12:
                break
        if len(cycles) >= 12:
            break

    # Identify docs, tests, config, god files, and hotspots
    doc_files = [f for f in files if f.path.lower().endswith((".md", ".rst")) or "readme" in f.path.lower()]
    has_readme = any(f.path.lower() in ("readme.md", "readme.rst", "readme.txt") for f in files)
    test_files = [
        f for f in files
        if any(tok in f.path.lower() for tok in ("test_", "_test.", ".test.", ".spec.", "/tests/", "/__tests__/"))
    ]
    code_files = [
        f for f in files
        if f.language not in ("markdown", "text", "json", "yaml", "css", "html")
    ]
    test_ratio_pct = round((len(test_files) * 100.0) / max(1, len(code_files)), 1)

    god_files = []
    hotspots = []
    for f in files:
        sc = sym_counts.get(f.path, 0)
        fi = len(fan_in.get(f.path, set()))
        fo = len(fan_out.get(f.path, set()))
        lc = f.line_count or 0
        if (lc >= 350 or sc >= 25) and f.language not in ("json", "markdown", "text"):
            god_files.append({
                "path": f.path,
                "lines": lc,
                "symbols": sc,
                "fan_in": fi,
                "fan_out": fo,
            })
        risk_score = round(fi * 8.0 + fo * 3.0 + (lc / 60.0) + (sc * 0.9), 1)
        if risk_score >= 4.0 and f.language not in ("json", "markdown", "text"):
            hotspots.append({
                "path": f.path,
                "language": f.language,
                "lines": lc,
                "symbols": sc,
                "fan_in": fi,
                "fan_out": fo,
                "risk_score": risk_score,
                "risk_level": "high" if (fi >= 5 or lc >= 450 or risk_score >= 28) else ("medium" if risk_score >= 12 else "low"),
            })
    god_files.sort(key=lambda x: (x["lines"], x["symbols"]), reverse=True)
    hotspots.sort(key=lambda x: x["risk_score"], reverse=True)

    # Contributor Bus Factor from CommitRecord
    author_commits: dict[str, int] = {}
    for c in commits:
        name = (c.author_name or "Unknown").strip()
        author_commits[name] = author_commits.get(name, 0) + 1
    total_commits = sum(author_commits.values())
    sorted_authors = sorted(author_commits.items(), key=lambda kv: kv[1], reverse=True)
    top_author_name = sorted_authors[0][0] if sorted_authors else None
    top_author_pct = round((sorted_authors[0][1] * 100.0) / total_commits, 1) if total_commits > 0 else 0.0
    bus_factor_risk = (
        "unknown" if total_commits == 0
        else ("high" if top_author_pct >= 80 or len(sorted_authors) <= 1 else ("medium" if top_author_pct >= 60 else "low"))
    )

    # 4 Scored Research Dimensions (0..100)
    docs_score = min(100, (55 if has_readme else 15) + min(30, len(doc_files) * 10) + (15 if snap.file_count >= 5 else 5))
    coupling_density = round(len(deps) / max(1, len(code_files)), 2)
    mod_penalty = min(45, len(cycles) * 12 + len(god_files) * 7 + (12 if coupling_density > 4.0 else 0))
    modularity_score = max(20, 96 - mod_penalty)
    testing_score = min(100, int(25 + min(75, test_ratio_pct * 2.8))) if code_files else 50
    risk_penalty = min(50, len([h for h in hotspots if h["risk_level"] == "high"]) * 8 + (18 if bus_factor_risk == "high" else (8 if bus_factor_risk == "medium" else 0)))
    stability_score = max(25, 95 - risk_penalty)

    health_score = int(round(docs_score * 0.22 + modularity_score * 0.30 + testing_score * 0.23 + stability_score * 0.25))
    grade = "A" if health_score >= 82 else ("B" if health_score >= 68 else ("C" if health_score >= 52 else "D"))

    # Actionable Prioritized Research Recommendations
    recommendations: list[dict] = []
    if not has_readme:
        recommendations.append({
            "priority": "high",
            "title": "Bổ sung tệp README.md hướng dẫn kiến trúc & cài đặt" if vi else "Add root README.md with setup & architecture guide",
            "detail": "Kho mã chưa có README gốc — người tiếp quản phải suy luận từ mã nguồn." if vi else "No root README found; onboarding depends purely on static code inference.",
            "path": hotspots[0]["path"] if hotspots else None,
        })
    if cycles:
        recommendations.append({
            "priority": "high",
            "title": f"Gỡ {len(cycles)} vòng lặp phụ thuộc giữa các module" if vi else f"Break {len(cycles)} circular import cycles",
            "detail": f"Phát hiện phụ thuộc vòng tròn ({' → '.join(cycles[0])}), dễ gây lỗi khởi tạo và khó tách kiểm thử." if vi else f"Circular dependency detected ({' -> '.join(cycles[0])}).",
            "path": cycles[0][0],
        })
    if god_files:
        top_god = god_files[0]
        recommendations.append({
            "priority": "high" if top_god["lines"] >= 600 else "medium",
            "title": f"Tách nhỏ tệp quá lớn: {top_god['path']} ({top_god['lines']} dòng)" if vi else f"Split oversized god file: {top_god['path']} ({top_god['lines']} lines)",
            "detail": f"Tệp tập trung {top_god['symbols']} hàm/lớp và được {top_god['fan_in']} tệp khác phụ thuộc — rủi ro cao khi chỉnh sửa." if vi else f"Concentrates {top_god['symbols']} symbols with fan-in {top_god['fan_in']}.",
            "path": top_god["path"],
        })
    if test_ratio_pct < 12.0 and len(code_files) >= 5:
        recommendations.append({
            "priority": "medium",
            "title": f"Tăng độ phủ tệp kiểm thử (hiện tại {len(test_files)}/{len(code_files)} tệp ≈ {test_ratio_pct}%)" if vi else f"Increase automated test files ({len(test_files)}/{len(code_files)} ≈ {test_ratio_pct}%)",
            "detail": "Nên bổ sung unit test trước tiên cho các tệp điểm nóng (Blast Radius cao nhất) ở bảng bên dưới." if vi else "Prioritize unit tests on the highest fan-in hotspot files below.",
            "path": hotspots[0]["path"] if hotspots else None,
        })
    if bus_factor_risk == "high" and top_author_name:
        recommendations.append({
            "priority": "medium",
            "title": f"Rủi ro phụ thuộc nhân sự (Bus Factor): {top_author_name} chiếm {top_author_pct}% commit" if vi else f"High Bus Factor risk: {top_author_name} authored {top_author_pct}% of commits",
            "detail": "Kiến thức hệ thống tập trung vào 1 tác giả; nên ghi tài liệu các module lõi và phân bổ review." if vi else "Knowledge is concentrated in a single contributor; document core modules and share code reviews.",
            "path": hotspots[0]["path"] if hotspots else None,
        })
    if not recommendations:
        recommendations.append({
            "priority": "low",
            "title": "Cấu trúc kho mã cân bằng và dễ bảo trì" if vi else "Balanced, maintainable codebase structure",
            "detail": "Không phát hiện vòng lặp phụ thuộc hay tệp phình to nghiêm trọng trong snapshot hiện tại." if vi else "No circular imports or severe god files detected in this snapshot.",
            "path": hotspots[0]["path"] if hotspots else None,
        })

    return {
        "repository_id": repo.id,
        "repo_name": f"{repo.owner}/{repo.name}",
        "display_name": repo.display_name or repo.name,
        "commit_sha": snap.commit_sha,
        "branch": snap.branch or repo.default_branch or "main",
        "health_score": health_score,
        "grade": grade,
        "metrics": {
            "files": snap.file_count,
            "code_files": len(code_files),
            "total_lines": total_lines,
            "avg_lines_per_file": avg_lines,
            "symbols": snap.symbol_count,
            "dependencies": len(deps),
            "coupling_density": coupling_density,
            "test_files": len(test_files),
            "test_ratio_pct": test_ratio_pct,
            "doc_files": len(doc_files),
            "has_readme": has_readme,
            "findings_count": len(findings),
            "commits_analyzed": total_commits,
            "contributors": len(sorted_authors),
        },
        "dimensions": [
            {
                "id": "onboarding",
                "label": "Tài liệu & Tiếp quản" if vi else "Docs & Onboarding",
                "score": docs_score,
                "detail": f"{len(doc_files)} tệp tài liệu" + (" · Có README" if has_readme else " · Thiếu README") if vi else f"{len(doc_files)} doc files",
            },
            {
                "id": "modularity",
                "label": "Kiến trúc & Tách mô-đun" if vi else "Modularity & Coupling",
                "score": modularity_score,
                "detail": f"{len(cycles)} vòng lặp · {len(god_files)} tệp phình to" if vi else f"{len(cycles)} cycles · {len(god_files)} god files",
            },
            {
                "id": "testing",
                "label": "Kiểm thử tự động" if vi else "Test Coverage",
                "score": testing_score,
                "detail": f"{len(test_files)} tệp test ({test_ratio_pct}%)" if vi else f"{len(test_files)} test files ({test_ratio_pct}%)",
            },
            {
                "id": "stability",
                "label": "Độ ổn định & Rủi ro" if vi else "Stability & Risk",
                "score": stability_score,
                "detail": f"Bus Factor: {bus_factor_risk}" + (f" ({top_author_pct}%)" if total_commits else ""),
            },
        ],
        "bus_factor": {
            "risk": bus_factor_risk,
            "contributors": len(sorted_authors),
            "top_author": top_author_name,
            "top_author_pct": top_author_pct,
            "top_authors": [{"name": n, "commits": c} for n, c in sorted_authors[:5]],
        },
        "hotspots": hotspots[:10],
        "god_files": god_files[:8],
        "circular_dependencies": cycles[:8],
        "recommendations": recommendations,
    }
