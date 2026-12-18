# Trạng thái Archaeologist Intelligence V1

## Tích hợp Final-633 — 2026-12-11

| Hạng mục | Trạng thái | Bằng chứng / giới hạn |
|---|---|---|
| Adapter Final | VERIFIED | ZIP CRC đạt; 8 checksum adapter khớp; base revision đúng; LoRA rank 16/alpha 32. |
| Chuyển adapter GGUF | VERIFIED | llama.cpp b13146, 392 tensors, 80.767.648 byte, SHA-256 `8c30ecac08658fb767cbe72942ed61fd03a00a55099534e95b94e473b667cfb5`. |
| Inference Final | VERIFIED | `/v1/models` có `archaeologist:final-633`; `/lora-adapters` có adapter-final scale 1.0; source-grounded generation thành công và khác base-only cùng prompt. |
| Website/FastAPI | VERIFIED cho health | `http://localhost:3000` HTTP 200; FastAPI `/api/llm/health` báo Final available; `hi` fast path Chatbox trả lời. |
| Chất lượng Final | PENDING | Kaggle benchmark artifact ghi `adapter_sha256: null`; không có so sánh độc lập Final với V2. |
| Full feature E2E | PENDING | Chưa kiểm GitHub/ZIP mới, repository không README, ERD, patch sandbox, multi-turn/tool navigation qua browser sau chuyển model. |
| Backend tests | PARTIAL | 84 backend không phụ thuộc Git + 6 code-edit unit đạt; 2 ca Git integration bỏ qua do backend image thiếu Git. Full run dừng ở test Git đầu tiên: 18 pass trước khi fail vì executable `git` không có. |
| Worker/frontend | VERIFIED | Worker 6/6; frontend stream 2/2; TypeScript kết thúc không lỗi. |
| Frontend production build | NOT TESTED | Chưa chạy trong lượt tích hợp này; frontend container đang dùng image cũ, thiếu test source mới. |

Khởi động: `scripts\start-local-final-633.cmd`. Rollback: `scripts\rollback-local-v2.cmd`. Chi tiết ở `MODEL_INTEGRATION_GUIDE_VI.md` và `research/RESUME_STATE.md`.

## Cập nhật V3 và tích hợp

Dataset V3 gồm **110 mẫu đã chấp nhận** từ bảy repository, chia **57 train / 7 validation / 46 test**. Giữ nguyên 105 mẫu V2 theo từng split, thêm năm mẫu về phục hồi lỗi, giới hạn thời gian request, vòng đời SQLite, xác thực ở view và vòng đời HTTP server. Qua kiểm tra repo, source family, path, evidence và 3.857 cặp đoạn trích liên split. Kết quả Kaggle V2 do người dùng quản lý, chưa được nhập vào workspace.

### Pipeline thu thập và duyệt

```sh
python research/build_dataset_v3.py fetch
python research/build_dataset_v3.py collect --limit 3000
python research/build_dataset_v3.py publish
python research/build_training_bundle.py kaggle-v3
```

Collector đọc Git objects theo SHA, xác nhận license, dùng AST Python hoặc dấu hiệu khai báo để lấy đoạn ứng viên đa ngôn ngữ, giới hạn kích thước, lọc dấu hiệu credential và phân phối lần lượt theo kho. Lần chạy thực tế tạo **3.000 ứng viên chờ duyệt**, lưu ở `research/collection_runs/v3-candidates.jsonl`. Hàng chờ không có trong ZIP. Mục tiêu 2.000 train còn thiếu 1.943 nhãn được duyệt.

Để mở rộng nguồn, đưa `--manifest` là JSON map từ tên kho đến `repo`, `revision`, `license`, `license_path`, `split` và `source_family`. Cho các fork, kho chứa code nguồn dùng chung hoặc cohort phụ thuộc vào cùng commit vào cùng một split. Dùng cùng manifest cho fetch, collect và publish. Duyệt ứng viên trong JSONL riêng với `id`, `decision`, `reviewer`, `rationale`, `evidence_sha256`, `task_type`, `instruction`, `answer`, rồi chạy `publish --reviews <đường-dẫn>`. Recheck source và checksum diễn ra lúc xuất; người duyệt vẫn chịu trách nhiệm về nghĩa của đáp án. Tác vụ lỗi, sửa mã và hiệu năng cần thêm test hoặc đo thật từ nguồn được phép.

### Runtime và phạm vi bao phủ

Chatbox thêm tool chỉ đọc cho impact, chất lượng và chỉ dấu bảo mật từ index, bên cạnh ERD/API. Tool và citation dùng snapshot đã qua phân quyền. Kiểm citation ở chat chặt hơn với định danh và số liệu trong nguồn. Lịch sử Git được trình bày dưới dạng metadata repository. Stream xử lý frame UTF-8/CRLF và ẩn phần suy luận được đánh dấu; inference có giới hạn đang chạy, hàng chờ và timeout riêng. Cảnh báo busy vẫn có thể trả các vị trí evidence đã truy xuất. Frontend và parser-worker giữ entry point hiện có.

Các nhóm đã có đường chạy hoặc evidence tĩnh gồm overview/DNA, chức năng, stack/kiến trúc, file/symbol, API/E2E, ERD, dependency/impact, Git/PR, findings, bảo mật và chất lượng, docs drift, coverage và snapshot diff, hỏi đáp, giải thích vùng chọn, bản nháp code và research. Quản trị tài khoản, import, share, ghi chú, export, điều hướng và thao tác lifecycle tiếp tục dùng API/giao diện xác định. Khả năng phát hiện mọi chức năng trên kho chưa thấy, đối chứng hiệu năng/technical debt, chạy xác minh bản vá do model đề xuất và độ chính xác suy luận trên các nhóm còn thưa chưa được nghiệm thu. Danh sách tính năng source đầy đủ có trong audit trước.

Ghi chú lịch sử V2: pipeline import adapter, GGUF và health probe dùng `research/integrate_model.py`; llama.cpp được chọn do Ollama không nạp LoRA ở cấu hình này. Trạng thái mới nhất của adapter Final và website nằm ở bảng đầu tài liệu.

### Xác minh vòng này

- **88 bài backend qua trên PostgreSQL 16 thật** trong Compose cô lập. Startup FastAPI và migration qua. Container, volume thử nghiệm và mạng đã được dọn. Cấu hình Compose local và overlay production qua kiểm cấu hình; overlay không publish cổng PostgreSQL, backend hay inference.
- **16 bài research, 4 parser-worker và 2 frontend qua.** TypeScript qua; ESLint không còn cảnh báo hoặc lỗi. CLI Next.js vẫn thông báo `next lint` sẽ ngừng hỗ trợ ở Next.js 16.
- **110 mẫu V3 qua kiểm tokenizer Qwen trên CPU** với Transformers 5.20.2. Đáp án giải mã khớp và có EOS; token dài nhất lần lượt 809/518/1.001. ZIP V3 có notebook và split đã duyệt; CPU dry-run sau giải nén đã xác minh split. V3 chưa chạy fine-tuning. GPU inference, triển khai full-stack với adapter và kiểm tải vẫn chờ môi trường đích.

Các mục dưới đây ghi nhận kết quả của vòng V2 trước đó.

## Đã triển khai

- LLM registry hiện có được dùng chung cho đường hội thoại và các tác vụ sinh văn bản. Chatbox dùng ngữ cảnh theo repository/snapshot, history có giới hạn, chuẩn hóa tiếng Việt, so khớp lỗi gõ, semantic routing qua provider và nhãn nhiều tác vụ.
- Retrieval dùng chunk và symbol từ parser, lexical BM25, vector hash hoặc embedding nếu cấu hình, reciprocal rank fusion, xếp hạng lại theo symbol/intent, cạnh phụ thuộc và cache gắn với repo/snapshot. Kết quả chunk được đối chiếu với file gốc. Tool ERD/API vận hành tĩnh trên snapshot đã cấp quyền. Khi provider lỗi, endpoint dự án có bằng chứng trả vị trí truy xuất và trạng thái `model_unavailable`.
- Đường sửa code tạo diff có range trong snapshot, kiểm cú pháp Python nếu phù hợp, không ghi snapshot và không thực thi shell do mô hình sinh. Thao tác áp dụng vẫn đi qua xác nhận nháp trong workspace.
- V2 dùng nguồn công khai có license, test độc lập theo repository, hai nhãn ERD và một regression replay từ upstream. Notebook V2 giữ Torch Kaggle, gate CUDA NF4 forward/backward thực, kiểm tokenizer/assistant mask và yêu cầu một optimizer step có thay đổi LoRA cùng checkpoint trước lượt chính.
- Runner đánh giá base/adapter, gồm recall range, citation đối chiếu range, ERD FK, set F1 và tool selection trên ca có nhãn, marker định vị, TTFT và độ trễ end-to-end offline. Dùng proxy identifier để kiểm căn cứ. Không chạy mã do dự đoán sinh ra.

## Chưa chứng minh

- Dataset V2 có 55 mẫu train, thấp hơn mục tiêu 20.000 và chưa bao phủ toàn bộ chức năng. Chưa có checkpoint Kaggle, baseline A–D, điểm đo suy luận thật hoặc kiểm chứng DDP. Không xác nhận đã đạt chất lượng phát hành.
- Chưa có đầy đủ nhãn độc lập cho factual entailment, unsupported claims, đa lượt diện rộng, patch test-pass và profiling. Tập benchmark lấy corpus từ các excerpt đã kiểm chứng; benchmark qua ingest repository mới và endpoint deployed vẫn cần chạy.
- PostgreSQL Compose, nghiệm thu Ollama với model V2, khả năng chạy trong RTX 3050 4 GB và hiệu năng serving thực tế còn chờ. GPU trên máy local không được dùng để train.

## Kiểm thử và tệp V2

- 100 bài kiểm thử CPU đã qua, gồm 84 backend với SQLite, 12 research và 4 parser-worker. Frontend TypeScript và lint đã chạy xong, lint có sáu cảnh báo. Strict dry-run và khởi động evaluator đã chạy từ ZIP giải nén riêng. Chat template và assistant mask qua cả 105 dòng với Transformers 5.20.2. Trong lượt này không có test CPU nào thất bại ở lần chạy cuối.
- App thay đổi ở `backend/app/chat_router.py` và `backend/tests/test_contextual_intent.py` để kiểm đường phục hồi khi provider lỗi, range/snapshot và diff nháp chỉ đọc.
- Dataset và huấn luyện thay đổi ở `build_dataset_v2.py`, `build_training_bundle.py`, `train_lora.py`, `evaluate_training.py`, `kaggle_preflight.py`, `pytest.ini`, `tests/test_dataset_v2.py`, notebook Full Training, các JSONL, stats và license V2. Các thay đổi runtime của pilot được giữ lại.
- Tool browser không tìm thấy tab Kaggle đã xác thực có thể truy cập. Không có phiên GPU điều khiển được từ lượt làm việc này, nên các cell GPU vẫn cần chạy trong notebook của người dùng.
# Bàn giao dataset Final

Cập nhật tập theo quota gồm 633 train, 200 validation và 271 test. Phần tăng là 200 test contract tĩnh và 125 định vị ngoại lệ, giữ nguyên chỉ tiêu lõi và không tính là ca sửa lỗi đã chạy test. Hybrid retrieval có thể dùng embedding ở snapshot được phủ một phần, không so điểm vector hash với vector semantic. Chưa đo chất lượng với embedding thật trong phiên này.

Kiểm thử mới nhất cho bản sửa upload, Chatbox và ERD nằm trong `CRITICAL_FUNCTIONAL_VERIFICATION.md`. Các hạng mục còn lại được ghi ở cuối báo cáo.

Mốc mới nhất được ghi ở `DELIVERY_V2_REPORT.md`. Website đã dùng V2 qua Compose overlay. Bộ backend chạy lại đạt 88/88. Đã xuất bản rà theo quota riêng, còn thiếu mẫu cho các nhóm nghiên cứu ít dữ liệu.

| Hạng mục | Trạng thái | Kết quả |
|---|---|---|
| Dataset Final | VERIFIED | 1.589 train, 200 validation, 271 test từ 12 repository. Đã kiểm 13.890 ứng viên và 614.906 cặp evidence giữa các split. |
| Kiểm duyệt | VERIFIED | Excel và HTML có bộ lọc theo tác vụ, ngôn ngữ, repository, split và trạng thái. Dataset chờ người dùng duyệt. |
| Tokenizer | VERIFIED | 2.060 mẫu qua kiểm tra assistant-only mask. Số token tối đa train/validation/test lần lượt 809/518/1.001. |
| Notebook và ZIP | IMPLEMENTED | Các cell Python biên dịch được, ZIP kiểm tra CRC và strict CPU dry-run đã qua. Chờ phê duyệt và phiên Kaggle để chạy GPU. |
| Feature inventory | IMPLEMENTED | 15 page Next.js, 78 khai báo FastAPI, 36 component, 6 migration và 27 hàm worker có chỉ mục source. Chưa nghiệm thu từng tab và luồng. |
| Chất lượng đa nhiệm | PENDING | 1.532/1.589 train thuộc năm nhóm chứng minh AST. Hội thoại, ERD, patch có test runtime, điều hướng và tool calling cần thêm nguồn. Chưa có điểm benchmark A–D. |
| V2 runtime | VERIFIED | llama.cpp b13146 nạp adapter thật, metadata scale 1.0, có kết quả streaming trên hai mẫu V2 độc lập, FastAPI health trả HTTP 200 và đúng model. Xem EVALUATION_V2_LOCAL.md. |
| Kiểm thử ứng dụng | VERIFIED một phần | 16 research, 4 parser-worker và 2 frontend test đạt. TypeScript và lint frontend đạt. Với PostgreSQL cô lập, backend có 87 đạt và 1 lỗi điều hướng Change Lab. Đã sửa xung đột đối số action trong `chat_router.py` và chạy lại đúng ca lỗi thành công. Trang chủ trả HTTP 200. Chatbox trình duyệt đến V2 và toàn bộ website E2E còn chờ nghiệm thu. |

