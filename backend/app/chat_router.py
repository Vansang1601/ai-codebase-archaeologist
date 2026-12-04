from __future__ import annotations
import json
import re
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .auth import get_current_user_optional, require_repo_access
from .auth_models import User
from .database import get_db
from .llm import get_llm_client, load_prompt, provider_error
from .llm.chat_provider import get_chat_client, get_chat_status
from .models import ChatMessage, Repository
from .rate_limit import check_daily_quota
from .retrieval import evidence_url, latest_snapshot, retrieve

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatRequest(BaseModel):
    project_id: Optional[str] = None
    message: str = Field(min_length=1, max_length=4000)
    stream: bool = True
    history: list[dict[str, str]] = Field(default_factory=list)


def classify_intent(message: str, has_project: bool) -> str:
    """Phân loại ý định: hỏi về dự án ('project'), hỏi chung ('general'), hoặc chưa chọn dự án ('no_project')."""
    low = message.lower().strip()
    greeting_kw = (
        "xin chào", "chào bạn", "hello", "hi ", "hey", "bạn là ai",
        "bạn làm được gì", "cảm ơn", "thank", "tạm biệt",
    )
    if any(low == k or low.startswith(k) for k in greeting_kw) and len(low) < 60:
        return "general"

    project_hints = (
        "dự án", "project", "repo", "kho mã", "file", "tệp", "hàm", "function",
        "api", "endpoint", "database", "bảng", "commit", "tác giả", "cấu trúc",
        "nợ kỹ thuật", "lỗi", "bảo mật", "luồng", "trang này", "module", "code này",
    )
    asks_project = any(k in low for k in project_hints)

    if not has_project:
        return "no_project" if asks_project else "general"

    # Nếu đã chọn dự án nhưng hỏi kiến thức lập trình chung không nhắc tới dự án/file
    general_hints = ("là gì", "khác gì", "so sánh", "hướng dẫn", "cách dùng", "ví dụ")
    if any(g in low for g in general_hints) and not asks_project and not re.search(r"\.(py|ts|tsx|js|jsx|sql|md)\b", low):
        return "general"

    return "project"


def _format_sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _save_turn(
    db: Session,
    project_key: str,
    user_id: Optional[str],
    intent: str,
    user_text: str,
    assistant_text: str,
    evidence_items: list[dict],
) -> None:
    db.add(ChatMessage(
        project_id=project_key,
        user_id=user_id,
        role="user",
        intent=intent,
        content=user_text,
    ))
    db.add(ChatMessage(
        project_id=project_key,
        user_id=user_id,
        role="assistant",
        intent=intent,
        content=assistant_text,
        evidence_json=json.dumps(evidence_items, ensure_ascii=False) if evidence_items else None,
    ))
    db.commit()


@router.get("/status")
def chat_status():
    return get_chat_status()


@router.post("")
def chat_endpoint(
    payload: ChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    actor = user.id if user else (request.client.host if request.client else "anon")
    check_daily_quota(actor, "chat", "RATE_LIMIT_CHAT_PER_DAY", 100, "hỏi Chatbox")
    project_id = (payload.project_id or "").strip() or None
    repo: Optional[Repository] = None
    snapshot = None

    if project_id and project_id != "general":
        repo = db.get(Repository, project_id)
        if not repo:
            raise HTTPException(status_code=404, detail="Không tìm thấy dự án")
        if user is not None:
            require_repo_access(repo, user)
        snapshot = latest_snapshot(db, repo.id)

    has_project = bool(repo and snapshot)
    intent = classify_intent(payload.message, has_project)
    project_key = repo.id if repo else "general"
    user_id = user.id if user else None

    # Trường hợp người dùng hỏi về dự án nhưng chưa dán link GitHub / .zip
    if intent == "no_project":
        reply = (
            "Hiện tại bạn chưa chọn kho mã nào để phân tích. "
            "Hãy dán **URL GitHub** hoặc tải lên tệp **.zip** ở trang chủ, sau đó tôi sẽ đọc toàn bộ mã nguồn và giải đáp chi tiết từng tệp, từng dòng cho bạn."
        )
        _save_turn(db, project_key, user_id, intent, payload.message, reply, [])
        if not payload.stream:
            return {"answer": reply, "intent": intent, "evidence": [], "grounded": True}

        def _no_proj_sse():
            yield _format_sse("evidence", {"intent": intent, "evidence": []})
            yield _format_sse("delta", {"text": reply})
            yield _format_sse("done", {"answer": reply, "intent": intent, "evidence": []})

        return StreamingResponse(_no_proj_sse(), media_type="text/event-stream")

    # Chuẩn bị ngữ cảnh RAG nếu intent == "project"
    evidence_items: list[dict] = []
    messages: list[dict[str, str]] = []

    if intent == "project" and repo and snapshot:
        _snap, scored = retrieve(db, repo.id, payload.message, top_k=6)
        context_blocks: list[str] = []

        if snapshot.summary_json:
            context_blocks.append(f"[TỔNG QUAN DỰ ÁN ĐÃ PHÂN TÍCH]\n{snapshot.summary_json[:4000]}")

        for idx, item in enumerate(scored, start=1):
            c = item.chunk
            ev = {
                "id": f"E{idx}",
                "path": c.path,
                "line_start": c.line_start,
                "line_end": c.line_end,
                "commit_sha": snapshot.commit_sha,
                "github_url": evidence_url(repo, snapshot.commit_sha, c.path, c.line_start, c.line_end),
                "score": round(item.score, 4),
                "symbol_name": c.symbol_name,
            }
            evidence_items.append(ev)
            context_blocks.append(
                f"[E{idx}] path={c.path} lines={c.line_start}-{c.line_end}\n"
                f"--- BEGIN UNTRUSTED EVIDENCE ---\n{c.content}\n--- END UNTRUSTED EVIDENCE ---"
            )

        sys_prompt = load_prompt("project_expert") or "Bạn là chuyên gia phân tích mã nguồn."
        messages.append({"role": "system", "content": sys_prompt})
        for turn in payload.history[-6:]:
            if turn.get("role") in ("user", "assistant") and turn.get("content"):
                messages.append({"role": turn["role"], "content": str(turn["content"])[:2000]})
        messages.append({
            "role": "user",
            "content": f"Dự án: {repo.owner}/{repo.name}\nCâu hỏi: {payload.message}\n\nBằng chứng:\n\n" + "\n\n".join(context_blocks),
        })
    else:
        sys_prompt = load_prompt("general_chat") or "Bạn là trợ lý kỹ thuật phần mềm hữu ích."
        messages.append({"role": "system", "content": sys_prompt})
        for turn in payload.history[-6:]:
            if turn.get("role") in ("user", "assistant") and turn.get("content"):
                messages.append({"role": turn["role"], "content": str(turn["content"])[:2000]})
        messages.append({"role": "user", "content": payload.message})

    try:
        if intent == "general":
            # Do not forward repository evidence or old project history.
            messages = [messages[0], messages[-1]]
            client = get_chat_client()
        else:
            client = get_llm_client()
    except ValueError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc)
        ) from exc

    if not payload.stream:
        try:
            ans = client.chat(messages, stream=False)
            assert isinstance(ans, str)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=provider_error(exc)) from exc
        _save_turn(db, project_key, user_id, intent, payload.message, ans, evidence_items)
        return {"answer": ans, "intent": intent, "evidence": evidence_items, "grounded": bool(evidence_items)}

    def _stream_sse():
        if intent == "project":
            yield _format_sse("status", {"message": "Đang đọc file & truy xuất bằng chứng..."})
        else:
            yield _format_sse("status", {"message": "Đang suy nghĩ câu trả lời..."})
        yield _format_sse("evidence", {"intent": intent, "evidence": evidence_items})

        chunks_out: list[str] = []
        try:
            stream_iter = client.chat(messages, stream=True)
            for delta in stream_iter:
                if delta:
                    chunks_out.append(delta)
                    yield _format_sse("delta", {"text": delta})
            full_answer = "".join(chunks_out).strip() or "Không nhận được phản hồi từ mô hình."
            _save_turn(db, project_key, user_id, intent, payload.message, full_answer, evidence_items)
            yield _format_sse("done", {"answer": full_answer, "intent": intent, "evidence": evidence_items})
        except Exception as exc:
            err_msg = provider_error(exc)
            yield _format_sse("error", {"message": err_msg})

    return StreamingResponse(_stream_sse(), media_type="text/event-stream")


@router.get("/history/{project_id}")
def get_chat_history(
    project_id: str,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    rows = list(
        db.scalars(
            select(ChatMessage)
            .where(ChatMessage.project_id == project_id)
            .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
            .limit(100)
        ).all()
    )
    return {
        "project_id": project_id,
        "messages": [
            {
                "id": r.id,
                "role": r.role,
                "intent": r.intent,
                "content": r.content,
                "evidence": json.loads(r.evidence_json) if r.evidence_json else [],
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.delete("/history/{project_id}")
def clear_chat_history(
    project_id: str,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    db.execute(delete(ChatMessage).where(ChatMessage.project_id == project_id))
    db.commit()
    return {"status": "cleared", "project_id": project_id}
