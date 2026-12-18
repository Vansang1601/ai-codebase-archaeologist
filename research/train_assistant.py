"""Rebuild the CPU routing model. No chat logs or third-party API calls required."""
import hashlib
import json
import random
import sys
from pathlib import Path
from collections import Counter
from itertools import product

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.intent_model import tokens, predict, load
from app.contextual_intent import normalize

# Human-authored concept groups. Hold out entire question patterns for evaluation.
PAGES = {
    "guide": "hướng dẫn|hướng dẫn sử dụng|trang chỉ dẫn|cách dùng web|tài liệu sử dụng|user guide|getting started|tutorial|hướng dẫn cho người mới",
    "code": "mã nguồn|đoạn mã nguồn|source code|code của dự án|cây thư mục|trình xem mã|source explorer|file tree|chỗ đọc code",
    "overview": "tổng quan|thông tin dự án|tóm tắt dự án|tổng quan dự án|project summary|overview|project dna|giới thiệu dự án",
    "report": "xuất báo cáo|tải báo cáo|báo cáo pdf|report export|xuất pdf|export report|download report|xuất file",
    "library": "thư viện|thư viện dự án|kho đã lưu|dự án đã phân tích|library|saved projects|danh sách dự án|saved repositories",
    "research": "nghiên cứu ai|huấn luyện|train ai|ai research|phòng nghiên cứu|tập dữ liệu|dataset|training lab",
    "features": "bản đồ chức năng|luồng chức năng|bản đồ api|danh sách chức năng|feature journey|api evidence|chức năng dự án|feature map",
    "dependencies": "sơ đồ phụ thuộc|đồ thị phụ thuộc|dependencies|dependency graph|đồ thị module|liên kết tệp|sơ đồ module|module graph",
    "timeline": "lịch sử git|dòng thời gian|timeline|git history|lịch sử thay đổi|lịch sử commit|commit history|code time machine",
    "findings": "chất lượng mã|chất lượng code|findings|code quality|nợ kỹ thuật|technical debt|kết quả kiểm tra|đánh giá chất lượng",
    "erd": "erd|lược đồ dữ liệu|sơ đồ dữ liệu|sơ đồ bảng|database diagram|sơ đồ cơ sở dữ liệu|sơ đồ quan hệ|database schema",
    "ai": "hỏi đáp dự án|giải mã|hỏi ai|hỏi về dự án|comprehension lab|project questions|giải mã dự án|chat với dự án",
    "home": "trang chủ|phân tích dự án mới|nhập link github|nhập dự án|tải zip lên|import repository|homepage|upload zip",
    "profile": "hồ sơ cá nhân|tài khoản của tôi|profile|my account|hồ sơ|thông tin cá nhân|trang cá nhân|user profile",
    "security": "mục bảo mật|kiểm tra bảo mật|báo cáo bảo mật|security audit|bảo mật|security tab|security overview|kiểm tra an toàn",
    "discovery": "change lab|sổ tay dẫn chứng|evidence notebook|kế hoạch cải tiến|improvement planner|discovery studio|phân tích tác động|impact analysis",
}
TASKS = {
    "explain": "giải thích|phân tích|mô tả cách hoạt động của|explain|walk me through|diễn giải|nêu đầu vào và đầu ra của|giúp tôi hiểu",
    "diagnose": "tại sao bị lỗi ở|tìm nguyên nhân lỗi trong|why does this fail in|kiểm tra exception trong|vì sao lại sai ở|debug|lỗi logic ở đâu trong|chẩn đoán lỗi",
    "optimize": "tối ưu|giảm thời gian chạy của|optimize|độ phức tạp của|làm sao để tăng tốc|cải thiện hiệu năng của|tối ưu bộ nhớ trong|phân tích hiệu năng của",
    "tests": "viết test cho|test cases for|kiểm thử|đề xuất ca kiểm thử cho|cách test|các trường hợp biên của|unit tests for|lập kế hoạch kiểm thử",
}
LOCATE = "mở {}|đưa tôi tới {}|dẫn mình đến {}|chuyển đến {}|không thấy {}|{} ở đâu|tìm {} ở đâu|cho xem {}|tôi muốn vào {}|open {}|go to {}|where is {}|kh tìm thấy {}|show me {}|đưa tớ qua {}|vào {}"
SUBJECTS = "hàm này|file đang mở|đoạn code này|đoạn đang bôi đen|luồng đăng nhập|hàm tính tiền|đoạn mã vừa chọn|vòng lặp|controller|api|truy vấn sql|đoạn này|phần xử lý lỗi|module|function|this method|this code|đoạn mã nguồn|component|phần này"


def generate(rng):
    seen = set()
    for label, subjects in {**PAGES, **TASKS}.items():
        if label in PAGES:
            bases = [p.format(area + word) for p, area, word in product(
                LOCATE.split("|"), ["", "mục ", "trang ", "phần ", "tab "], subjects.split("|"))]
            limit = 700
        else:
            bases = [verb + " " + subject for verb, subject in product(subjects.split("|"), SUBJECTS.split("|"))]
            limit = 2200
        variants = [prefix + base + suffix for base, prefix, suffix in product(
            bases, ["", "bạn ", "làm ơn ", "giúp mình ", "Archie ", "bạn có thể "],
            ["", " nhé", " giúp tôi", " được không", " với", " giúp em"])]
        rng.shuffle(variants)
        for text in variants:
            key = normalize(text)
            if key in seen:
                continue
            seen.add(key)
            yield text, label
            limit -= 1
            if not limit:
                break
        assert limit == 0


def main():
    import numpy as np
    rng = random.Random(20261213)
    rows = list(generate(rng))
    assert len(rows) == 20000
    labels = sorted(PAGES.keys() | TASKS.keys())
    vocab = sorted({k for text, _ in rows for k in tokens(text)})
    ids = {k: i for i, k in enumerate(vocab)}
    samples = [([ids[k] for k in tokens(text)], labels.index(label)) for text, label in rows]
    weights = np.zeros((len(ids), len(labels)))
    for epoch in range(6):
        rng.shuffle(samples)
        for idx, y in samples:
            score = weights[idx].sum(axis=0)
            prob = np.exp(score - score.max())
            prob /= prob.sum()
            prob[y] -= 1
            weights[idx] -= 0.15 / (1 + epoch * 0.3) * prob
    model = dict(version=1, labels=labels, weights=dict(zip(vocab, np.rint(weights * 1000).astype(int).tolist())))
    dest = ROOT / "backend/app/intent_weights.json"
    dest.write_text(json.dumps(model, separators=(",", ":")), encoding="utf8")
    load.cache_clear()
    checks = [(frame.format(phrase), label) for label, phrases in PAGES.items()
              for phrase in phrases.split("|") for frame in ("tui kiếm mãi chẳng ra {}", "xin chuyển qua {} cho tớ")]
    checks += [(verb + " bước xử lý giỏ hàng", label) for label, verbs in TASKS.items() for verb in verbs.split("|")]
    assert not {normalize(q) for q, _ in checks} & {normalize(q) for q, _ in rows}
    correct = sum(predict(text)[0] == label for text, label in checks)
    report = dict(type="softmax intent classifier, not Qwen", synthetic=True, seed=20261213, epochs=6,
                  training=len(rows), classes=Counter(y for _, y in rows),
                  held_out_templates=len(checks), correct=correct, shared_concepts=True,
                  model_sha256=hashlib.sha256(dest.read_bytes()).hexdigest())
    Path(__file__).with_name("intent_metrics.json").write_text(json.dumps(report, indent=2))
    print(report)


if __name__ == "__main__":
    main()

