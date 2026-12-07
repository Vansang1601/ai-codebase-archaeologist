"""Allowlisted navigation, independent of model-generated URLs or instructions."""
import unicodedata

def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.lower()) if not unicodedata.combining(c)).replace('đ','d')

# target, VI reply, EN reply, workspace requirement, sign-in requirement, aliases
FEATURES=(
 ('research','Phòng nghiên cứu AI cho phép chọn hai kho mã đã phân tích, đọc code và tài liệu mô tả, kiểm duyệt rồi xuất JSONL.','AI Research prepares and reviews two-source examples from two indexed repositories.',False,True,('nghien cuu ai','train ai','huan luyen','training dataset','ai research','dataset')),
 ('guide','Hướng dẫn sử dụng giải thích cách nhập repository, phân tích, hỏi đáp và kiểm chứng.','The guide explains importing, analysis, Q&A and evidence.',False,False,('huong dan su dung','cach su dung web','user guide','how to use the website','huong dan website')),
 ('library','Thư viện quản lý các dự án đã phân tích.','The library lists your analyzed repositories.',False,True,('thu vien','library','du an da phan tich','saved repositories')),
 ('report','Mở cửa sổ xuất báo cáo của dự án đang chọn.','Open the report export dialog for the selected repository.',True,False,('xuat bao cao','export report','download report','tai bao cao')),
 ('discovery','Không gian nghiên cứu có Change Lab, sổ tay dẫn chứng và kế hoạch cải tiến.','Discovery Studio includes Change Lab, Evidence Notebook and Improvement Planner.',True,False,('change lab','phan tich tac dong','impact analysis','so tay dan chung','evidence notebook','ke hoach cai tien','improvement planner')),
 ('features','Bản đồ API hiển thị các khai báo route Python và hàm xử lý tìm được.','API Evidence shows detected Python routes and handlers.',True,False,('ban do api','feature journey','api evidence','ban do chuc nang')),
 ('dependencies','Mục Phụ thuộc hiển thị đồ thị quan hệ tệp và module.','Dependencies displays the indexed file and module graph.',True,False,('do thi phu thuoc','dependency graph','dependencies','phu thuoc')),
 ('timeline','Timeline hiển thị lịch sử commit và PR đã thu thập.','Timeline displays indexed commits and pull requests.',True,False,('lich su git','timeline','code time machine','git history')),
 ('findings','Mục chất lượng hiển thị các finding có dẫn chứng và mức độ ưu tiên.','Findings displays evidence-backed static analysis findings.',True,False,('no ky thuat','technical debt','findings','chat luong ma')),
 ('overview','Tổng quan & Mã nguồn hiển thị mục đích, công nghệ, chức năng và tệp.','Overview & Code displays purpose, technology, capabilities and source files.',True,False,('project dna','source explorer','tong quan du an','kham pha ma nguon')),
 ('profile','Hồ sơ quản lý thông tin tài khoản.','Profile manages your account.',False,True,('ho so ca nhan','profile','tai khoan cua toi','my account')),
 ('home','Trang chủ nhận link GitHub hoặc ZIP; ZIP cần đăng nhập.','Home accepts GitHub URLs or ZIP archives; ZIP requires sign-in.',False,False,('phan tich du an moi','analyze new repository','nhap link github','import repository')),
 ('login','Trang đăng nhập sử dụng phương thức xác thực được cấu hình.','Sign in using a configured authentication method.',False,False,('dang nhap web','dang nhap website','sign in to website','login page')),
)

ALLOWED_ACTIONS = frozenset({
    "research", "guide", "library", "report", "discovery", "features",
    "dependencies", "timeline", "findings", "overview", "profile", "home", "login",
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
    return '\n'.join(f'{a}: {vi} {en}' for a,vi,en,*_ in FEATURES)

def route_question(question, mode, has_repo, signed_in, locale='vi'):
    q=norm(question)
    if mode=='repo':return None
    # In Auto, route only explicit navigation/support requests, not source investigation.
    if mode!='web' and not any(w in q for w in ('o dau','mo ','vao ','dua toi','chuyen den','toi muon','cach su dung','how to','where','open ','go to','navigate','export report','xuat bao cao','train ai','huan luyen')):return None
    for key,vi,en,workspace,login,aliases in FEATURES:
        if any(a in q for a in aliases):
            if login and not signed_in:return {'answer':'Bạn cần đăng nhập trước.' if locale=='vi' else 'Please sign in first.','action':'login'}
            if workspace and not has_repo:return {'answer':'Hãy phân tích và chọn một repository trước.' if locale=='vi' else 'Analyze and select a repository first.','action':'home'}
            return {'answer':vi if locale=='vi' else en,'action':key}
    return None
