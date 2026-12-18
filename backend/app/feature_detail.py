"""Code-grounded feature detail enrichment for project overview cards.

Turns generic capability buckets into concrete, project-specific feature breakdowns:
- Refined title matching the actual files in this repository
- Concrete sub-actions derived from real Servlets/Controllers/Services/Routes/Views
- Actual routes, SQL tables, audience/roles, and 3-layer file grouping (UI / Logic / Data)
"""
from __future__ import annotations

import posixpath
import re
from collections import OrderedDict

from .static_features import extract_routes

_SQL_TBL_RE = re.compile(
    r"\b(?:FROM|JOIN|INTO|UPDATE|DELETE\s+FROM)\s+[`\"\[\]]?([A-Za-z_][A-Za-z0-9_]{1,48})[`\"\[\]]?",
    re.I,
)
_SQL_SKIP = {
    "select", "from", "where", "set", "values", "into", "table", "dual", "null",
    "true", "false", "and", "or", "not", "as", "on", "in", "by", "order", "group",
    "limit", "case", "when", "then", "else", "end", "inner", "left", "right", "join",
}
_HTML_HEADING_RE = re.compile(r"<(?:h1|h2|title)\b[^>]*>(.*?)</(?:h1|h2|title)>", re.I | re.S)
_SUFFIX_STRIP_RE = re.compile(
    r"(servlet|controller|service|handler|router|routes|route|endpoint|endpoints|api|dao|repository|repo|model|page|view|screen|component|manager|helper|util|utils|config|impl)$",
    re.I,
)

# Concrete token-to-Vietnamese action phrases (combined dynamically from real class/file names)
_PHRASE_VI: list[tuple[tuple[str, ...], str]] = [
    (("book", "checkout"), "Đặt mua sách & thanh toán"),
    (("payment", "claim"), "Xác nhận & đối chiếu thanh toán"),
    (("payment", "status"), "Tra cứu trạng thái thanh toán"),
    (("payment", "webhook"), "Nhận & đối soát Webhook thanh toán"),
    (("payment", "config"), "Cấu hình cổng thanh toán"),
    (("admin", "payment"), "Quản trị & duyệt đơn thanh toán"),
    (("admin", "book", "order"), "Quản trị đơn đặt mua sách"),
    (("admin", "order"), "Quản trị & xử lý đơn hàng"),
    (("admin", "product"), "Quản trị danh mục & sản phẩm"),
    (("admin", "category"), "Quản trị danh mục phân loại"),
    (("admin", "banner"), "Quản trị banner & quảng cáo"),
    (("admin", "course"), "Quản trị khóa học & chương trình"),
    (("admin", "lesson"), "Quản trị bài giảng & nội dung"),
    (("admin", "dashboard"), "Bảng điều khiển quản trị hệ thống"),
    (("admin", "notification"), "Quản trị & gửi thông báo hệ thống"),
    (("admin", "user"), "Quản trị tài khoản & phân quyền"),
    (("admin", "auth"), "Xác thực & phân quyền quản trị"),
    (("learning", "dashboard"), "Thống kê tiến độ học tập"),
    (("learning", "profile"), "Hồ sơ & mục tiêu học tập"),
    (("forgot", "password"), "Quên mật khẩu & khôi phục qua email"),
    (("reset", "password"), "Đặt lại mật khẩu tài khoản"),
    (("change", "password"), "Đổi mật khẩu người dùng"),
    (("user", "detail"), "Tải thông tin xác thực & phân quyền người dùng"),
    (("flashcard",), "Ôn tập từ vựng bằng thẻ Flashcard"),
    (("vocab",), "Học & tra cứu danh sách từ vựng"),
    (("vocabulary",), "Học & tra cứu danh sách từ vựng"),
    (("grammar",), "Học & luyện tập ngữ pháp"),
    (("pronunciation",), "Luyện phát âm & nghe"),
    (("listening",), "Luyện kỹ năng nghe"),
    (("speaking",), "Luyện kỹ năng nói"),
    (("ai", "service"), "Trợ lý AI hỗ trợ hỏi đáp & luyện tập"),
    (("ai",), "Tính năng trợ lý AI thông minh"),
    (("chat",), "Hội thoại & hỏi đáp trực tuyến"),
    (("course",), "Xem & quản lý khóa học"),
    (("lesson",), "Học bài giảng & theo dõi tiến độ"),
    (("quiz",), "Làm bài kiểm tra & chấm điểm"),
    (("exam",), "Thi thử & đánh giá năng lực"),
    (("enrollment",), "Đăng ký ghi danh khóa học"),
    (("checkout",), "Đặt hàng & xử lý thanh toán"),
    (("cart",), "Quản lý giỏ hàng"),
    (("payment",), "Xử lý giao dịch thanh toán"),
    (("order",), "Quản lý đơn hàng & lịch sử mua"),
    (("product",), "Xem & quản lý sản phẩm"),
    (("category",), "Phân loại & duyệt danh mục"),
    (("review",), "Đánh giá & nhận xét của người dùng"),
    (("notification",), "Nhận & xem thông báo"),
    (("dashboard",), "Tổng quan số liệu & hoạt động"),
    (("profile",), "Xem & cập nhật hồ sơ cá nhân"),
    (("register",), "Đăng ký tài khoản mới"),
    (("signup",), "Đăng ký tài khoản mới"),
    (("login",), "Đăng nhập & tạo phiên làm việc"),
    (("signin",), "Đăng nhập tài khoản"),
    (("logout",), "Đăng xuất & hủy phiên"),
    (("oauth",), "Đăng nhập liên kết (OAuth / Google / GitHub)"),
    (("auth",), "Xác thực & kiểm soát phiên truy cập"),
    (("security",), "Cấu hình bảo mật & phân quyền đường dẫn"),
    (("search",), "Tìm kiếm & lọc dữ liệu"),
    (("export",), "Xuất tệp báo cáo / dữ liệu"),
    (("report",), "Tổng hợp & hiển thị báo cáo"),
    (("upload",), "Tải lên tệp & lưu trữ dữ liệu"),
    (("book",), "Tra cứu & quản lý đầu sách"),
    (("borrow",), "Đăng ký mượn & theo dõi trả sách"),
    (("loan",), "Quản lý phiếu mượn trả"),
    (("repair",), "Tiếp nhận & theo dõi phiếu sửa chữa"),
    (("quotation",), "Lập & duyệt báo giá"),
    (("invoice",), "Tạo & in hóa đơn"),
    (("stock",), "Theo dõi tồn kho & xuất nhập kho"),
    (("booking",), "Đặt chỗ / đặt lịch trực tuyến"),
    (("appointment",), "Đặt lịch hẹn & quản lý ca khám"),
    (("article",), "Đọc & quản lý bài viết"),
    (("blog",), "Đăng tải & quản lý bài viết Blog"),
    (("comment",), "Gửi & kiểm duyệt bình luận"),
]

_PHRASE_EN: list[tuple[tuple[str, ...], str]] = [
    (("book", "checkout"), "Book checkout & order payment"),
    (("payment", "claim"), "Payment confirmation & claim verification"),
    (("payment", "status"), "Payment status lookup"),
    (("payment", "webhook"), "Payment webhook reconciliation"),
    (("admin", "payment"), "Admin payment review & approval"),
    (("admin", "course"), "Admin course management"),
    (("admin", "dashboard"), "System administration dashboard"),
    (("admin", "notification"), "Admin broadcast & notifications"),
    (("learning", "dashboard"), "Learning progress analytics"),
    (("learning", "profile"), "Learner profile & study preferences"),
    (("forgot", "password"), "Password recovery flow"),
    (("flashcard",), "Flashcard vocabulary drills"),
    (("ai",), "AI study assistant & Q&A"),
    (("course",), "Course catalog & management"),
    (("lesson",), "Lesson viewer & completion tracking"),
    (("checkout",), "Order checkout & payment"),
    (("cart",), "Shopping cart management"),
    (("product",), "Product catalog & management"),
    (("order",), "Order processing & history"),
    (("notification",), "User notifications inbox"),
    (("dashboard",), "Metrics & activity dashboard"),
    (("profile",), "User profile & account details"),
    (("register",), "User registration"),
    (("login",), "User sign-in & session creation"),
    (("logout",), "Sign-out & session revocation"),
    (("auth",), "Authentication & access control"),
]


def _tokenize_name(path: str) -> list[str]:
    stem = posixpath.basename(path).rsplit(".", 1)[0]
    cleaned = _SUFFIX_STRIP_RE.sub("", stem) or stem
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", cleaned)
    spaced = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", spaced)
    toks = [t.lower() for t in re.split(r"[^A-Za-z0-9]+", spaced) if t]
    # Also add parent folder hint if admin/auth
    parent = posixpath.dirname(path).lower()
    if "/admin" in f"/{parent}" and "admin" not in toks:
        toks.insert(0, "admin")
    return toks


def _extract_view_heading(content: str) -> str:
    for tag in ("h1", "h2", "title"):
        m = re.search(rf"<{tag}\b[^>]*>(.*?)</{tag}>", content or "", re.I | re.S)
        if not m:
            continue
        cleaned = re.sub(r"<[^>]+>|\{\{[^}]*\}\}|<%[\s\S]*?%>|<\?[\s\S]*?\?>|\$\{[^}]*\}", " ", m.group(1))
        cleaned = " ".join(cleaned.split()).strip()
        if 3 <= len(cleaned) <= 75:
            return cleaned
    return ""


def _extract_tables(content: str) -> list[str]:
    found: list[str] = []
    for m in _SQL_TBL_RE.finditer(content or ""):
        t = m.group(1).lower()
        if t not in _SQL_SKIP and len(t) >= 2 and t not in found:
            found.append(t)
    return found


def _classify_layer(path: str) -> str:
    low = path.lower()
    if low.endswith((".jsp", ".html", ".htm", ".cshtml", ".razor", ".blade.php", ".vue", ".svelte", ".css", ".scss")) or "/views/" in f"/{low}" or "/pages/" in f"/{low}" or "/components/" in f"/{low}" or "/webapp/" in f"/{low}" or low.endswith(("page.tsx", "page.jsx")):
        return "ui"
    if any(k in low for k in ("dao", "model", "entity", "repository", "schema", "migration", "prisma", "database")) or low.endswith(".sql"):
        return "data"
    return "logic"


def _human_action_title(path: str, content: str, vi: bool) -> str:
    toks = set(_tokenize_name(path))
    table = _PHRASE_VI if vi else _PHRASE_EN
    for req_toks, phrase in table:
        if all(any(rt == tk or (len(rt) >= 4 and rt in tk) for tk in toks) for rt in req_toks):
            return phrase
    # Try view heading if UI file
    heading = _extract_view_heading(content)
    if heading:
        return heading
    stem = posixpath.basename(path).rsplit(".", 1)[0]
    cleaned = _SUFFIX_STRIP_RE.sub("", stem) or stem
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", cleaned).replace("_", " ").replace("-", " ").strip()
    return spaced[:60] if spaced else stem


def _refine_capability_title(cid: str, default_title: str, paths: list[str], vi: bool) -> str:
    joined = " ".join(p.lower() for p in paths)
    if cid == "commerce":
        if "payment" in joined and ("book" in joined or "course" in joined or "subscription" in joined) and "cart" not in joined:
            return "Thanh toán & Đơn đặt mua" if vi else "Payments & Order Checkout"
        if "payment" in joined and "checkout" in joined and "product" not in joined:
            return "Thanh toán, Checkout & Xác nhận giao dịch" if vi else "Checkout & Payment Verification"
    if cid == "admin_report":
        has_export = any(k in joined for k in ("export", "report", "docx", "pdf", "csv"))
        has_learning = "learning" in joined or "course" in joined or "lesson" in joined
        if not has_export:
            if has_learning:
                return "Bảng điều khiển Quản trị & Thống kê Học tập" if vi else "Admin & Learning Analytics Dashboard"
            return "Bảng điều khiển Quản trị & Thống kê" if vi else "Admin & Analytics Dashboard"
    if cid == "user_profile":
        has_notif = "notification" in joined
        has_learning = "learning" in joined
        if has_notif and has_learning:
            return "Thông báo Hệ thống & Hồ sơ Học tập" if vi else "Notifications & Learning Profile"
        if has_notif:
            return "Thông báo & Hồ sơ Người dùng" if vi else "Notifications & User Profile"
    if cid == "language_learning":
        has_ai = "ai" in joined or "chat" in joined
        has_fc = "flashcard" in joined
        if has_ai and has_fc:
            return "Học Ngoại ngữ, Flashcard & Trợ lý AI" if vi else "Language Learning, Flashcards & AI Assistant"
        if has_fc:
            return "Học Ngoại ngữ, Từ vựng & Flashcard" if vi else "Language Learning, Vocabulary & Flashcards"
    if cid == "auth":
        if "forgot" in joined or "reset" in joined:
            return "Đăng nhập, Đăng ký & Khôi phục Mật khẩu" if vi else "Auth, Registration & Password Recovery"
    return default_title


def enrich_capabilities(
    capabilities: list[dict],
    file_map: dict[str, str],
    lang_map: dict[str, str],
    vi: bool = True,
) -> list[dict]:
    """Enrich every capability with concrete actions, routes, tables, audience, and 3-layer files."""
    # Pre-extract static routes per file
    routes_by_file: dict[str, list[dict]] = {}
    for p, content in file_map.items():
        if lang_map.get(p) in ("python", "typescript", "javascript", "php", "java", "csharp"):
            rts = extract_routes(p, content)
            if rts:
                routes_by_file[p] = rts

    enriched: list[dict] = []
    for cap in capabilities:
        cid = cap.get("id", "")
        files = list(cap.get("files") or [])
        if not files:
            enriched.append(cap)
            continue

        # 1. Refine capability title to match actual codebase contents
        title = _refine_capability_title(cid, cap.get("title", ""), files, vi)

        # 2. Split files into UI / Logic / Data layers
        layers: dict[str, list[str]] = {"logic": [], "ui": [], "data": []}
        for fp in files:
            layers[_classify_layer(fp)].append(fp)

        # 3. Detect concrete roles/audience
        has_admin = any("admin" in fp.lower() for fp in files)
        has_user = any(
            "admin" not in fp.lower()
            and not any(x in fp.lower() for x in ("config", "util", "webhook"))
            for fp in files
        )
        if has_admin and has_user:
            audience = "Quản trị viên (Admin) & Người dùng" if vi else "Admins & End Users"
        elif has_admin:
            audience = "Quản trị viên (Admin)" if vi else "Administrators"
        elif cid == "auth":
            audience = "Khách & Người dùng đã đăng nhập" if vi else "Guests & Signed-in Users"
        else:
            audience = "Người dùng hệ thống" if vi else "End Users"

        # 4. Extract concrete sub-features/actions from logic files first, then data/UI files
        ordered_candidates = layers["logic"] + layers["data"] + layers["ui"]
        actions: list[dict] = []
        seen_titles: set[str] = set()
        cap_routes: list[str] = []
        cap_tables: list[str] = []

        for fp in ordered_candidates:
            content = file_map.get(fp, "")
            f_routes = routes_by_file.get(fp, [])
            f_tables = _extract_tables(content)
            for t in f_tables:
                if t not in cap_tables:
                    cap_tables.append(t)
            for rt in f_routes:
                r_lbl = f"{'/'.join(rt.get('methods') or ['GET'])} {rt['route']}"
                if r_lbl not in cap_routes:
                    cap_routes.append(r_lbl)

            # Skip pure CSS or tiny partial helper files when building user-facing actions
            if fp.lower().endswith((".css", ".scss")) or posixpath.basename(fp).startswith("_"):
                continue
            if len(actions) >= 6:
                continue

            act_title = _human_action_title(fp, content, vi)
            norm_t = act_title.lower()
            if norm_t in seen_titles:
                continue
            seen_titles.add(norm_t)

            role_tag = ("Admin" if "admin" in fp.lower() else ("Hệ thống" if any(k in fp.lower() for k in ("webhook", "config", "security")) else ("Người dùng" if vi else "User")))
            first_route = f_routes[0] if f_routes else None
            detail_parts: list[str] = []
            if first_route:
                methods_str = "/".join(first_route.get("methods") or ["GET"])
                detail_parts.append(f"{methods_str} {first_route['route']}")
            if f_tables:
                detail_parts.append((f"Bảng: {', '.join(f_tables[:3])}") if vi else f"Tables: {', '.join(f_tables[:3])}")
            if first_route and first_route.get("template_references"):
                v_name = posixpath.basename(first_route["template_references"][0]["name"])
                detail_parts.append((f"Giao diện: {v_name}") if vi else f"View: {v_name}")
            if not detail_parts:
                layer = _classify_layer(fp)
                if layer == "data":
                    detail_parts.append("Truy vấn & thao tác cơ sở dữ liệu" if vi else "Database access & persistence")
                elif layer == "ui":
                    detail_parts.append("Màn hình hiển thị & gửi biểu mẫu" if vi else "UI page & user form")
                else:
                    detail_parts.append("Xử lý nghiệp vụ máy chủ" if vi else "Server-side business logic")

            actions.append({
                "title": act_title,
                "detail": " · ".join(detail_parts),
                "role": role_tag,
                "path": fp,
                "line": (first_route.get("line_start") if first_route else 1) or 1,
                "route": first_route["route"] if first_route else "",
                "methods": first_route.get("methods", []) if first_route else [],
            })

        # 5. Build a specific, evidence-backed summary sentence (replaces generic boilerplate!)
        if actions:
            action_names = ", ".join(a["title"] for a in actions[:4])
            tbl_suffix = ""
            if cap_tables:
                tbl_suffix = (
                    f" Dữ liệu thao tác trên bảng {', '.join(cap_tables[:4])}."
                    if vi
                    else f" Operates on tables: {', '.join(cap_tables[:4])}."
                )
            route_suffix = ""
            if cap_routes:
                route_suffix = (
                    f" ({len(cap_routes)} tuyến xử lý đã xác minh.)"
                    if vi
                    else f" ({len(cap_routes)} verified routes.)"
                )
            specific_desc = (
                f"Cụ thể trong dự án gồm: {action_names}.{tbl_suffix}{route_suffix}"
                if vi
                else f"Specifically implements: {action_names}.{tbl_suffix}{route_suffix}"
            )
        else:
            specific_desc = cap.get("desc", "")

        enriched.append({
            **cap,
            "title": title,
            "desc": specific_desc,
            "audience": audience,
            "actions": actions,
            "routes": cap_routes[:8],
            "tables": cap_tables[:8],
            "layers": {
                "logic": layers["logic"][:8],
                "ui": layers["ui"][:8],
                "data": layers["data"][:8],
            },
        })

    return enriched
