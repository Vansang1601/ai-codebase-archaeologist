"""Bounded conversational routing. Model output is advisory and cannot execute actions."""
from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from difflib import SequenceMatcher

TASK_QUERIES = {
    "overview": "overview architecture purpose README features audience",
    "features": "features capabilities modules handlers routes workflows",
    "technology": "framework technology dependencies manifest package requirements frontend backend",
    "database": "database schema ERD model table foreign key migration sql",
    "api": "api endpoint route handler request response controller",
    "architecture": "architecture layers modules components frontend backend shared infrastructure",
    "history": "history commit pull request",
    "impact": "impact dependencies graph imports callers dependents",
    "importance": "important core files architecture services entrypoint dependency centrality",
    "explain": "function class method parameters return logic flow",
    "diagnose": "error bug exception validation cause",
    "security": "security authentication authorization permissions validation",
    "quality": "quality findings complexity duplicate technical debt completion",
    "optimize": "performance complexity profiling refactoring",
    "docs": "documentation README source implementation drift",
    "locate": "source path file symbol",
    "edit": "patch code correction",
}
ALIASES = {
    "overview": {
        "web j", "web gi", "web lm j", "du an lam gi", "du an nay lam gi", "du an nay la gi",
        "day la de tai gi", "de tai gi", "du an danh cho ai", "muc dich", "tong quan", "overview",
        "co bao nhieu dong ma", "bao nhieu dong ma", "bao nhieu dong code",
    },
    "features": {
        "co bn chuc nang", "bao nhieu chuc nang", "co nhung chuc nang nao", "co nhung chuc nang gi",
        "du an co chuc nang gi", "du an co nhung chuc nang gi", "co chuc nang gi", "nhung chuc nang gi",
        "chuc nang chinh", "chuc nang chinh la gi", "chuc nang la gi", "chuc nang nay hoat dong the nao",
        "tinh nang", "features",
    },
    "technology": {
        "cn", "cong nghe", "cong nghe gi", "dung cong nghe gi", "fe", "be", "fe dau", "be dau",
        "frontend su dung gi", "backend su dung gi", "stack", "frontend", "backend", "ngon ngu gi",
    },
    "database": {
        "db", "db dau", "erd", "database", "co so du lieu", "du lieu luu o dau", "luu o dau",
        "co bao nhieu bang", "co bn bang", "du an co database khong", "co database khong", "schema",
    },
    "api": {"api", "endpoint", "co nhung api nao", "route", "routes"},
    "architecture": {"kien truc", "kien truc du an", "kien truc he thong", "architecture"},
    "history": {"git", "commit", "pr", "lich su"},
    "impact": {
        "sua thi sao", "sua thi s", "neu sua thi sao", "neu sua doan nay thi sao",
        "co anh huong chuc nang nao khong", "impact", "tac dong", "phu thuoc",
        "ham nay duoc goi o dau", "duoc goi o dau", "tep nao su dung", "tep nao su dung no",
    },
    "importance": {
        "tep quan trong", "file quan trong", "file nao qtrong", "tep nao quan trong nhat",
        "nen doc tep nao truoc", "doc gi truoc", "xep hang tep", "important files", "key files",
    },
    "explain": {
        "gthich doan nay", "giai thich doan nay", "doan nay lam gi", "ham nay co tac dung gi",
        "dau vao va dau ra la gi", "dau vao dau ra", "explain",
    },
    "diagnose": {"loi j", "loi gi", "sao v", "sao vay", "why"},
    "security": {"bao mat", "security"},
    "quality": {
        "test j", "test gi", "kiem thu gi", "can kiem thu lai gi", "kiem thu lai gi",
        "danh gia het", "cham diem", "sach chua", "thieu gi", "review",
        "co loi j kh", "co loi gi khong", "co dau hieu phuc tap khong", "chat luong ma",
    },
    "optimize": {"toi uu", "optimize", "refactor"},
    "docs": {"docs", "tai lieu"},
    "locate": {"o dau", "file nao", "where", "code dau", "mo sc", "giao dien nam o dau", "backend xu ly o dau"},
    "edit": {"fix", "sua di", "fix it", "sua loi"},
}
REFERENCE = {
    "test j", "test gi", "sua thi sao", "sua thi s", "doan nay lam gi", "gthich doan nay",
    "o dau", "file nao", "sao v", "sao vay", "why", "where", "lam tiep", "con gi nua",
    "sua di", "fix it", "fix",
}
SOURCE_REFERENCE = re.compile(r"(?<![\w/])([\w./@+-]+\.[A-Za-z0-9]{1,8}):(?:L)?(\d+)(?:-(?:L)?(\d+))?")


@dataclass(frozen=True)
class IntentPlan:
    tasks: tuple[str, ...]
    query: str
    explicit_edit: bool = False


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    plain = "".join(char for char in decomposed if not unicodedata.combining(char)).replace("đ", "d")
    return " ".join(re.findall(r"\w+", plain))


def source_reference(question: str, history: list[dict[str, str]]) -> tuple[str, int, int] | None:
    def references(text):
        return {(path, int(start), int(end or start)) for path, start, end in SOURCE_REFERENCE.findall(text)}

    matches = references(question)
    if not matches and normalize(question) in REFERENCE:
        previous = next((turn["content"] for turn in reversed(history) if turn.get("role") == "assistant"), "")
        matches = references(previous)
    return next(iter(matches)) if len(matches) == 1 else None


def match_task(text: str) -> str | None:
    for task, aliases in ALIASES.items():
        if text in aliases:
            return task
    if not 5 <= len(text) <= 32:
        return None
    ranking = sorted(
        (max((SequenceMatcher(None, text, alias).ratio() for alias in aliases if len(alias) >= 5), default=0), task)
        for task, aliases in ALIASES.items() if task != "edit"
    )
    if ranking[-1][0] >= 0.85 and ranking[-1][0] - ranking[-2][0] >= 0.10:
        return ranking[-1][1]
    return None


def contextual_plan(
    question: str,
    history: list[dict[str, str]],
    *,
    path: str = "",
    classify: Callable[[str], str] | None = None,
) -> IntentPlan:
    normalized = normalize(question)
    parts = [normalize(x) for x in re.split(r"[,;&+]|\b(?:và|va|and|rồi)\b", question, flags=re.I)]
    matched = tuple(match_task(part) for part in parts if part)
    tasks = tuple(task for task in ALIASES if task in matched)
    explicit_edit = "edit" in tasks or bool(re.match(r"^(?:fix|sua|patch|repair)\b", normalized))
    if "impact" in tasks or normalized.endswith("thi sao"):
        explicit_edit = False
    referential = normalized in REFERENCE
    previous = [turn["content"][:420] for turn in history[-4:]
                if turn.get("role") in {"user", "assistant"} and turn.get("content")]
    rewrite = ""
    if classify and (not tasks or None in matched):
        data = json.dumps({"question": question[:3000], "prior_turns": previous, "selected_path": path}, ensure_ascii=False)
        try:
            proposal = json.loads(classify(data))
            if isinstance(proposal, dict):
                labels = proposal.get("tasks")
                if isinstance(labels, list):
                    valid = [label for label in labels[:6] if isinstance(label, str) and label in TASK_QUERIES]
                    tasks = tuple(dict.fromkeys((*tasks, *valid)))[:6]
                if isinstance(proposal.get("query"), str):
                    rewrite = proposal["query"][:420]
        except (ValueError, RuntimeError, OSError):
            pass
    inferred_terms = " ".join(TASK_QUERIES[task] for task in tasks)
    if "dang nhap" in normalized:
        inferred_terms += " login authentication auth signin"
    if normalized in {"test j","test gi","kiem thu gi"}:
        inferred_terms += " tests test cases assertions validation"
    context = " ".join(previous[-2:]) if referential else ""
    return IntentPlan(tasks, " ".join(filter(None, (question[:1200], path, rewrite, context, inferred_terms))), explicit_edit)
