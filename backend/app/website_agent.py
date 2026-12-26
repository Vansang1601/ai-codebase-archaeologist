"""Allowlisted navigation, independent of model-generated URLs or instructions."""
import re
import unicodedata
from .intent_model import predict
from .contextual_intent import normalize

def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.lower()) if not unicodedata.combining(c)).replace('đ','d')

# target, VI reply, EN reply, workspace requirement, sign-in requirement, aliases
FEATURES=(
 ('reading','Lộ trình đọc mã gợi ý thứ tự đọc các tệp.','Reading plan suggests files to read in order.',True,False,('lo trinh doc ma','lo trinh doc code','reading plan')),
 ('architecture','Kiến trúc hệ thống hiển thị các tầng và thành phần.','Architecture shows system layers and components.',True,False,('kien truc he thong','kien truc','system architecture','architecture')),
 ('handoff','Ghi chú lưu nhận xét về mã nguồn.','Notes collects source annotations.',True,False,('ghi chu','ghi chu du an','project notes','notes')),
 ('research','Phòng nghiên cứu AI cho phép chọn hai kho mã đã phân tích, đọc code và tài liệu mô tả, kiểm duyệt rồi xuất JSONL.','AI Research prepares and reviews two-source examples from two indexed repositories.',False,True,('nghien cuu ai','train ai','huan luyen','huan luyen ai','training dataset','ai research','dataset')),
 ('guide','Hướng dẫn sử dụng giải thích cách nhập repository, phân tích, hỏi đáp và kiểm chứng.','The guide explains importing, analysis, Q&A and evidence.',False,False,('huong dan su dung','cach su dung web','user guide','how to use the website','huong dan website','huong dan','huong dan dung web','cach dung web','guide','trang chi dan','tutorial','getting started')),
 ('library','Thư viện quản lý các dự án đã phân tích.','The library lists your analyzed repositories.',False,True,('thu vien','library','du an da phan tich','saved repositories')),
 ('report','Mở cửa sổ xuất báo cáo của dự án đang chọn.','Open the report export dialog for the selected repository.',True,False,('xuat bao cao','xuat bc','export report','download report','tai bao cao','bao cao pdf','xuat file','xuat pdf')),
 ('discovery','Mục Phân tích tác động giúp kiểm tra ảnh hưởng trước khi sửa mã nguồn.','Impact Analysis checks dependencies before editing source files.',True,False,('change lab','phan tich tac dong','impact analysis','so tay dan chung','evidence notebook','ke hoach cai tien','improvement planner')),
 ('features','Phân tích chức năng nhóm các luồng xử lý và tệp liên quan.','Features groups processing flows and related files.',True,False,('ban do api','feature journey','api evidence','ban do chuc nang','phan tich chuc nang','features','luong chuc nang','danh sach chuc nang','chuc nang','luong xu ly')),
 ('dependencies','Sơ đồ phụ thuộc hiển thị quan hệ giữa các tệp và module.','Dependencies displays the indexed file and module graph.',True,False,('so do phu thuoc','ban do phu thuoc','ban do ma nguon','ban do code','so do','code map','so do code','so do ma','so do ma nguon','code graph','do thi phu thuoc','dependency graph','dependencies','phu thuoc')),
 ('timeline','Timeline hiển thị lịch sử commit và PR đã thu thập.','Timeline displays indexed commits and pull requests.',True,False,('lich su git','timeline','code time machine','git history')),
 ('findings','Mục Chất lượng mã hiển thị độ phức tạp, trùng lặp và cảnh báo tĩnh kèm dẫn chứng.','Code Quality displays complexity, duplicates and static observations with sources.',True,False,('no ky thuat','technical debt','findings','chat luong ma','chat luong','co loi j kh')),
 ('code','Trình đọc mã hiển thị cây tệp và nội dung mã nguồn của dự án.','Code Reader shows the file tree and the source for this project.',True,False,('ma nguon','doan ma nguon','doan code','source code','source explorer','cay thu muc','file tree','trinh xem ma','trinh doc ma','trinh doc ma nguon','source reader','code','sc','ma nguon lich su','cho doc code')),
 ('overview','Tổng quan hiển thị đề tài, mục đích, chức năng chính, công nghệ và điểm bắt đầu.','Overview displays purpose, main features, technologies and starting points.',True,False,('project dna','tong quan du an','tong quan','overview')),
 ('erd','Cơ sở dữ liệu ERD hiển thị bảng, khóa chính/ngoại và quan hệ có bằng chứng.','Database ERD shows detected tables and relationships.',True,False,('erd','so do erd','luoc do du lieu','database diagram','so do co so du lieu','so do du lieu','so do bang','db','co so du lieu')),
 ('security','Mục Tiếp quản & Bảo mật hiển thị chỉ dấu tĩnh kèm nguồn.','Onboarding & Security shows static observations with sources.',True,False,('security audit','kiem tra bao mat','muc bao mat')),
 ('ai','Hội thoại mở khu vực hỏi đáp theo dự án.','Comprehension Lab opens repository questions.',True,False,('comprehension lab','giai ma','hoi dap du an')),
 ('profile','Hồ sơ quản lý thông tin tài khoản.','Profile manages your account.',False,True,('ho so ca nhan','profile','tai khoan cua toi','my account')),
 ('home','Trang chủ nhận liên kết GitHub, tệp ZIP/RAR và đoạn mã. Đăng nhập để tải tệp hoặc dán mã.','Home accepts GitHub URLs, ZIP/RAR archives and pasted code. Sign in to upload or paste code.',False,False,('phan tich du an moi','analyze new repository','nhap link github','import repository','trang chu','upload zip','tai zip len')),
 ('login','Trang đăng nhập sử dụng phương thức xác thực được cấu hình.','Sign in using a configured authentication method.',False,False,('dang nhap web','dang nhap website','sign in to website','login page')),
)

ALLOWED_ACTIONS = frozenset({
    "reading", "architecture", "handoff",
    "code", "research", "guide", "library", "report", "discovery", "features",
    "dependencies", "timeline", "findings", "overview", "profile", "home", "login", "erd", "security", "ai",
})


def validate_action(action: str | None, has_repo: bool, signed_in: bool) -> str | None:
    if not action or action not in ALLOWED_ACTIONS:
        return None
    for key, _vi, _en, workspace, login, _aliases in FEATURES:
        if key == action:
            if login and not signed_in:
                return "login"
            if workspace and not has_repo:
                return "home"
            return key
    return None


def website_context():
    return '\n'.join(f'{a}: {vi} {en}' for a,vi,en,*_ in FEATURES if a!="research")


# Only direct, unambiguous requests may trigger automatic page changes.
_PREFIX = re.compile(
    r"^(?:(?:archie|ban oi|ban|hay|vui long|giup|lam on|cho|nhe|toi muon|toi|tui|minh|em|"
    r"please|can you|i|co the) )*"
    r"(?:mo|den|vao|xem|tim|dan|chi|dua|chuyen|di|khong thay|khong tim thay|chang thay|"
    r"kh thay|kh tim thay|ko thay|k thay|khong biet|open|navigate|go to|show me|take me to|"
    r"where is|where can i find|can t find|cannot find|i can t find)\b"
)
_FIND = re.compile(r"\b(?:o dau|nam dau|cho nao|dau roi|dau vay|nam o dau|o cho nao|o muc nao)$")
_FILLER = re.compile(r"^(?:(?:giup|toi|minh|tui|em|den|toi|vao|sang|qua|cho|xem|o|phan|muc|trang|tab|nut|noi|cho|the|to|page|chuc nang cua) )+")
_SUFFIX = re.compile(r"(?: (?:voi|nhe|nha|giup|toi|minh|em|di|duoc khong|duoc ko|please|cua du an|cua toi|nay|page|tab|a))+$")
_BLOCK = re.compile(r"\b(?:dung mo|dung dan|dung chuyen|cho co|khong duoc|khong muon|khong can|khoan|do not|don t|never|giai thich|phan tich doan|vi du|tai sao|explain|why|how does|viet ham|viet code|loi gi|sua loi|neu|neu nhu|when|if)\b")
_ALIAS = {alias: key for key, *_, aliases in FEATURES for alias in aliases}


def direct_target(question):
    if len(question) > 180 or re.search(r'[\n\r{};=/\\:"“”<>#@]|[.]\w|\x60', question):
        return None
    q = _SUFFIX.sub("", normalize(question))
    if _BLOCK.search(q) or re.search(r"\b(?:va|hay la|hoac|and|or|roi|xoa|delete|then|remove)\b", q):
        return None
    q = re.sub(r"^sc code (?:dau|o dau)$","source code o dau",q)
    if q in {"xuat bc", "xuat bao cao"}:
        return "report"
    if q in {"code dau", "mo sc"}:
        return "code"
    if q in {"mo so do", "so do dau"}:
        return "dependencies"
    if q in {"db dau", "mo erd"}:
        return "erd"
    lead = _PREFIX.match(q)
    end = _FIND.search(q)
    if not lead and not end:
        return None
    noun = q[lead.end() if lead else 0:end.start() if end else None].strip()
    if not noun:
        return None
    short = _FILLER.sub("", noun)
    key = _ALIAS.get(noun) or _ALIAS.get(short)
    if key:
        return key
    if len({v for a, v in _ALIAS.items() if ' ' + a + ' ' in ' ' + short + ' '}) > 1:
        return None
    # Allow paraphrases only where the topic has a distinctive anchor as well.
    candidate, confidence = predict(short)
    anchors = {"guide": r"huong dan|chi dan|tutorial|guide|cach dung",
               "code": r"ma nguon|cay thu muc|source code|doc code|file tree",
               "library": r"thu vien|du an da phan tich|saved projects",
               "erd": r"so do (?:quan he|du lieu|bang)|erd",
               "research": r"huan luyen|nghien cuu ai|train ai",
               "report": r"xuat (?:bao cao|pdf)|tai bao cao"}
    if (confidence >= .83 and candidate in anchors and len(short.split()) <= 6
            and re.search(r"\b(?:" + anchors[candidate] + r")\b", short)
            and not re.search(r"\b(?:ham|file|tep|class|login|dinh nghia|xu ly|viet|cai dat|sua|loi|la gi|nhu the nao|dang nhap|api|function)\b", short)):
        return candidate
    return None


def route_question(question, mode, has_repo, signed_in, locale='vi'):
    if mode == "repo":
        return None
    q = normalize(question)
    key = direct_target(question)
    direct = key is not None
    if not direct:
        if "\x60" in question or "\n" in question or _BLOCK.search(q):
            return None
        if q in {"huong dan train ai", "huong dan huan luyen ai", "train ai", "huan luyen"}:
            key = "research"
        elif q in {"toi muon xuat bao cao", "xuat bao cao", "export report"}:
            key = "report"
        elif q in {"cach su dung web", "how to use the website", "huong dan su dung"}:
            key = "guide"
        elif mode == "web" or re.match(r"^(?:toi muon|cach|how to|huong dan) ", q):
            matches = {v for a, v in _ALIAS.items() if " " + a + " " in " " + q + " "}
            if len(matches) == 1:
                key = matches.pop()
    if not key:
        return None
    dest = validate_action(key, has_repo, signed_in)
    vi, en = next((vi, en) for k, vi, en, *_ in FEATURES if k == key)
    if dest == "login" and key != dest:
        vi, en = "Bạn cần đăng nhập để xem mục này.", "Sign in to use this feature."
    elif dest == "home" and key != dest:
        vi = "Bạn chưa chọn dự án. Chọn một kho đã phân tích trong Thư viện hoặc nhập dự án ở trang chủ."
        en = "Select an analyzed project in Library or import a project on the home page."
        if signed_in and key == 'code':
            dest = "library"
    return {"answer": vi if locale == "vi" else en, "action": dest,
            "auto_navigate": direct and dest == key and key != "login"}


_WEBSITE_FAQ: tuple[tuple[tuple[str, ...], str, str, str | None], ...] = (
    (
        ("ban la ai", "ban la gi", "archie la ai"),
        "Mình là **Archie** — trợ lý phân tích mã nguồn của hệ thống **AI Codebase Archaeologist**. Mình kết hợp phân tích tĩnh (AST, đồ thị phụ thuộc, ERD, chỉ số tệp) và mô hình ngôn ngữ để giúp bạn hiểu nhanh một dự án chưa từng đọc trước đó.",
        "I am **Archie**, the codebase analysis assistant in **AI Codebase Archaeologist**. I combine static analysis (AST, dependency graph, ERD, file metrics) with language models to explain unfamiliar repositories.",
        None,
    ),
    (
        ("ban giup duoc gi", "giup duoc gi", "lam duoc gi"),
        "Mình có thể giúp bạn:\n- **Tổng quan dự án**: nhận diện đề tài, công nghệ Frontend/Backend/DB, số tệp và điểm bắt đầu đọc.\n- **Giải thích chức năng & mã nguồn**: truy vết từ giao diện → API/route → hàm xử lý → bảng dữ liệu kèm trích dẫn `[E#]`.\n- **Đánh giá tác động & chất lượng**: xem trước các tệp bị ảnh hưởng khi sửa mã và cảnh báo phức tạp.\n- **Điều hướng nhanh**: mở đúng tab, đúng tệp, đúng dòng hoặc mở song song hai tệp.",
        "I can help you:\n- Summarize project topic, FE/BE/DB tech stack, and starting files.\n- Trace features from UI to backend handlers and database tables with `[E#]` citations.\n- Check change impact and static code quality findings.\n- Jump straight to a tab, file, line range, or side-by-side comparison.",
        None,
    ),
    (
        ("web nay dung de lam gi", "website nay dung de lam gi", "cach su dung website", "cach dung website", "cach su dung web", "dung web nhu the nao"),
        "**AI Codebase Archaeologist** giúp người mới tiếp nhận một kho mã chưa từng làm hiểu rõ dự án làm gì, công nghệ gì, dữ liệu lưu ở đâu và sửa mã ảnh hưởng tới đâu.\n1. Vào **Trang chủ** dán link GitHub, tải file `.zip/.rar` hoặc dán đoạn mã nguồn.\n2. Xem **Tổng quan** → **Phân tích chức năng** → **Trình đọc mã**.\n3. Bôi đen đoạn code để **Hỏi Archie**, **Phân tích tác động** hoặc **Lưu ghi chú**, rồi **Xuất báo cáo** PDF/Word/Markdown.",
        "**AI Codebase Archaeologist** helps newcomers understand unfamiliar codebases: purpose, features, architecture, database schema, and edit impact.\n1. Import a GitHub URL, ZIP/RAR archive, or snippet on the Home page.\n2. Explore **Overview**, **Features**, and **Code Reader**.\n3. Highlight code to ask Archie, inspect impact, save notes, and export PDF/Word/Markdown reports.",
        "guide",
    ),
    (
        ("lam sao tai du an len", "tai du an len", "upload zip", "tai zip", "tai file len"),
        "Để tải dự án lên phân tích: vào **Trang chủ** → mục **Tệp ZIP / RAR** → chọn hoặc kéo thả tệp `.zip`/`.rar` (hỗ trợ tệp lớn; cần đăng nhập tài khoản trước) rồi nhấn nút phân tích.",
        "To upload an archive: open **Home** → **ZIP / RAR Archive**, sign in if needed, drop your `.zip`/`.rar` file, and start analysis.",
        "home",
    ),
    (
        ("lam sao nhap github", "nhap link github", "nhap github", "phan tich github"),
        "Để phân tích kho GitHub: vào **Trang chủ** → ô **GitHub** → dán đường dẫn `https://github.com/owner/repo` (có thể chọn nhánh) rồi nhấn phân tích.",
        "To analyze a GitHub repository: open **Home** → **GitHub** input, paste `https://github.com/owner/repo`, and start analysis.",
        "home",
    ),
    (
        ("lam sao xem hai tep cung luc", "xem hai tep song song", "xem 2 tep", "so sanh hai tep", "hai tep cung luc"),
        "Để xem hai tệp song song: mở tab **Trình đọc mã**, chọn tệp thứ nhất trong cây thư mục, rồi chọn tệp thứ hai ở ô **So sánh song song (Compare with)** ngay phía trên vùng đọc mã. Bạn cũng có thể nhắn Archie **\"Cho xem cả hai\"** sau khi hỏi về một chức năng.",
        "To view two files side by side: open **Code Reader**, pick the first file, then select the second file in the **Compare with** dropdown above the editor.",
        "code",
    ),
    (
        ("lam sao xem ma nguon", "xem code o dau", "doc ma nguon"),
        "Mở tab **Trình đọc mã** ở thanh menu trái của dự án (hoặc nhấn `Mở mã` từ bất kỳ chức năng/bảng dữ liệu nào) để duyệt cây thư mục, tìm hàm và xem số dòng.",
        "Open **Code Reader** in the left workspace menu (or click `Open code` from any feature or table) to browse the file tree and source lines.",
        "code",
    ),
    (
        ("lam sao xem erd", "xem so do erd", "xem co so du lieu"),
        "Mở mục **Cơ sở dữ liệu (ERD)** dưới nhóm **Mã nguồn** ở menu trái để xem sơ đồ các bảng, cột, khóa chính/ngoại và quan hệ suy luận (nếu dự án có database).",
        "Open **Database ERD** under **Source** in the left sidebar to inspect tables, columns, keys, and declared/inferred relationships.",
        "erd",
    ),
    (
        ("lam sao xuat bao cao", "cach xuat bao cao", "xuat pdf", "xuat word"),
        "Mở mục **Xuất báo cáo** ở menu trái (dưới nhóm **Tài liệu**), chọn định dạng **PDF** (mặc định), **Word (.docx)** hoặc **Markdown**, tick các phần muốn đưa vào và nhấn **Tải báo cáo**.",
        "Open **Export Report** in the left sidebar under **Documents**, choose **PDF**, **Word (.docx)**, or **Markdown**, select sections, and download.",
        "report",
    ),
    (
        ("cach luu ghi chu", "lam sao luu ghi chu", "luu ghi chu nhu the nao"),
        "Có 2 cách lưu ghi chú:\n1. Trong **Trình đọc mã**, bôi đen đoạn code → chọn **Lưu ghi chú** trên thanh thao tác nổi.\n2. Hoặc mở trực tiếp tab **Ghi chú** ở menu trái để thêm nhận xét theo tệp và dòng.",
        "You can save notes in two ways: highlight code in **Code Reader** and click **Save note**, or open the **Notes** tab in the left sidebar.",
        "handoff",
    ),
    (
        ("lam sao tim mot ham", "tim ham", "tim mot ham", "tim trong ma"),
        "Trong **Trình đọc mã**, dùng ô tìm kiếm trên cây thư mục (nhấn `Ctrl+K` hoặc `Cmd+K`) rồi bấm **Tìm trong mã** để tìm chính xác tên hàm, route hoặc đoạn văn bản trong toàn dự án.",
        "In **Code Reader**, press `Ctrl+K` / `Cmd+K` to focus the search input and click **Search contents** to find functions or symbols across the snapshot.",
        "code",
    ),
)


def website_help_answer(question: str, has_repo: bool, signed_in: bool, locale: str = "vi") -> dict | None:
    q = normalize(question)
    if not q or len(question) > 220:
        return None
    for keys, vi_ans, en_ans, action_key in _WEBSITE_FAQ:
        if any(k in q for k in keys):
            # Avoid stealing repo-specific "web lm j" when a repo IS open and user didn't ask about "web nay"
            if keys[0] == "web nay dung de lam gi" and has_repo and "web nay" not in q and "website" not in q and "cach su dung web" not in q and "cach dung web" not in q:
                return None
            dest = validate_action(action_key, has_repo, signed_in) if action_key else None
            return {
                "answer": vi_ans if locale == "vi" else en_ans,
                "action": dest,
                "auto_navigate": False,
            }
    return None
