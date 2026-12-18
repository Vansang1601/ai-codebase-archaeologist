"""Allowlisted navigation, independent of model-generated URLs or instructions."""
import re
import unicodedata
from .intent_model import predict
from .contextual_intent import normalize

def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.lower()) if not unicodedata.combining(c)).replace('đ','d')

# target, VI reply, EN reply, workspace requirement, sign-in requirement, aliases
FEATURES=(
 ('research','Phòng nghiên cứu AI cho phép chọn hai kho mã đã phân tích, đọc code và tài liệu mô tả, kiểm duyệt rồi xuất JSONL.','AI Research prepares and reviews two-source examples from two indexed repositories.',False,True,('nghien cuu ai','train ai','huan luyen','huan luyen ai','training dataset','ai research','dataset')),
 ('guide','Hướng dẫn sử dụng giải thích cách nhập repository, phân tích, hỏi đáp và kiểm chứng.','The guide explains importing, analysis, Q&A and evidence.',False,False,('huong dan su dung','cach su dung web','user guide','how to use the website','huong dan website','huong dan','huong dan dung web','cach dung web','guide','trang chi dan','tutorial','getting started')),
 ('library','Thư viện quản lý các dự án đã phân tích.','The library lists your analyzed repositories.',False,True,('thu vien','library','du an da phan tich','saved repositories')),
 ('report','Mở cửa sổ xuất báo cáo của dự án đang chọn.','Open the report export dialog for the selected repository.',True,False,('xuat bao cao','export report','download report','tai bao cao','bao cao pdf','xuat file','xuat pdf')),
 ('discovery','Mục Nếu sửa mã giúp kiểm tra tác động qua quan hệ phụ thuộc.','Discovery Studio includes Change Lab, Evidence Notebook and Improvement Planner.',True,False,('change lab','phan tich tac dong','impact analysis','so tay dan chung','evidence notebook','ke hoach cai tien','improvement planner')),
 ('features','Bản đồ API hiển thị các khai báo route Python và hàm xử lý tìm được.','API Evidence shows detected Python routes and handlers.',True,False,('ban do api','feature journey','api evidence','ban do chuc nang','luong chuc nang','danh sach chuc nang','chuc nang','luong xu ly')),
 ('dependencies','Mục Phụ thuộc hiển thị đồ thị quan hệ tệp và module.','Dependencies displays the indexed file and module graph.',True,False,('so do code','so do ma','so do ma nguon','code graph','do thi phu thuoc','dependency graph','dependencies','phu thuoc')),
 ('timeline','Timeline hiển thị lịch sử commit và PR đã thu thập.','Timeline displays indexed commits and pull requests.',True,False,('lich su git','timeline','code time machine','git history')),
 ('findings','Mục chất lượng hiển thị các finding có dẫn chứng và mức độ ưu tiên.','Findings displays evidence-backed static analysis findings.',True,False,('no ky thuat','technical debt','findings','chat luong ma')),
 ('code','Mã nguồn & lịch sử hiển thị cây tệp và nội dung mã nguồn của dự án.','Code & History shows the file tree and the source for this project.',True,False,('ma nguon','doan ma nguon','doan code','source code','source explorer','cay thu muc','file tree','trinh xem ma','code','ma nguon lich su','cho doc code')),
 ('overview','Tổng quan & Mã nguồn hiển thị mục đích, công nghệ, chức năng và tệp.','Overview & Code displays purpose, technology, capabilities and source files.',True,False,('project dna','tong quan du an','tong quan','overview')),
 ('erd','Lược đồ dữ liệu hiển thị bảng và quan hệ có bằng chứng.','Database ERD shows detected tables and relationships.',True,False,('erd','luoc do du lieu','database diagram','so do co so du lieu','so do du lieu','so do bang')),
 ('security','Mục Tiếp quản & Bảo mật hiển thị chỉ dấu tĩnh kèm nguồn.','Onboarding & Security shows static observations with sources.',True,False,('security audit','kiem tra bao mat','muc bao mat')),
 ('ai','Hội thoại mở khu vực hỏi đáp theo dự án.','Comprehension Lab opens repository questions.',True,False,('comprehension lab','giai ma','hoi dap du an')),
 ('profile','Hồ sơ quản lý thông tin tài khoản.','Profile manages your account.',False,True,('ho so ca nhan','profile','tai khoan cua toi','my account')),
 ('home','Trang chủ nhận liên kết GitHub, tệp ZIP/RAR và đoạn mã. Đăng nhập để tải tệp hoặc dán mã.','Home accepts GitHub URLs, ZIP/RAR archives and pasted code. Sign in to upload or paste code.',False,False,('phan tich du an moi','analyze new repository','nhap link github','import repository','trang chu','upload zip','tai zip len')),
 ('login','Trang đăng nhập sử dụng phương thức xác thực được cấu hình.','Sign in using a configured authentication method.',False,False,('dang nhap web','dang nhap website','sign in to website','login page')),
)

ALLOWED_ACTIONS = frozenset({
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
