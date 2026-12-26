# Bàn giao Archie AI (Sky) — nhánh integration/mvp

Mục tiêu: chạy website với Qwen đã fine-tune trên máy thành viên, không cần huấn luyện lại để khởi động. Repo GitHub hiện công khai; chỉ đưa source được phép chia sẻ lên GitHub. Không đưa model, dữ liệu riêng, .env thật hoặc database cá nhân lên Git.

## 1. Lấy source
- Windows PowerShell; Git, Python 3.10+ (ưu tiên phiên bản tương thích nhóm đang dùng), Node/npm, Ollama và driver Vulkan NVIDIA/AMD.
- Máy mới: `git clone --branch integration/mvp https://github.com/Vansang1601/ai-codebase-archaeologist.git`.
- Máy đã có repo: kiểm tra `git status --short` trước. Không reset, không force-push; bảo toàn thay đổi riêng.
- Mở PowerShell tại thư mục root repo.

## 2. Nhận model riêng từ Ngoan
Giữ chính xác đường dẫn tương đối:
- research/model_artifacts/kaggle-v2/qwen2.5-coder-7b-instruct-q4_k_m.gguf
- research/model_artifacts/kaggle-final/adapter-final.gguf
- research/model_artifacts/kaggle-upgrade/adapter-upgrade.gguf
- research/model_artifacts/kaggle-upgrade/adapter/chat_template.jinja (cần cả khi chạy Final-633)
- research/work/llama-runtime-b13146/ (cả runtime với EXE, DLL và notices nếu được phép chia sẻ, không chỉ llama-server.exe).
- Từ E:/Downloads của Ngoan: Archie_Curated_adapter.zip và adapter-archie-curated.gguf, lưu cùng một thư mục đầu vào riêng.

Không sao chép .venv, node_modules, .env, .local-auth-secret, database/ZIP dự án cá nhân, research/work/archie-local/ hay Docker volumes. Kiểm tra checksum và quyền sử dụng tài nguyên. Không nạp chồng các adapter đã kế thừa nhau. Các tập dữ liệu huấn luyện riêng và bản vá cũ không cần để chạy web.

## 3. Chuẩn bị môi trường mới (chỉ khi chưa có)
```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r parser-worker\requirements.txt
npm.cmd --prefix frontend ci
ollama pull all-minilm:22m
```

Mở Ollama (localhost 11434), kiểm tra `ollama ps` chưa có model đang nạp trước khi chạy Qwen. Script kiểm tra tối thiểu 3072 MiB RAM khả dụng, 5120 MiB commit headroom và thiết bị Vulkan NVIDIA/AMD có ít nhất 3100 MiB VRAM trống. Không hạ ngưỡng. Chạy tuần tự một model. Không cần Qwen3-4B của Ollama cho luồng Qwen 7B này.

## 4. Khởi chạy Final-633 trước (môi trường local cô lập)
```powershell
.\scripts\start-archie-local.ps1 -Model final-633 -WithInference -Build
```
Giữ terminal đang chạy. Frontend http://127.0.0.1:3100; backend http://127.0.0.1:8100; inference cổng 11437. Script tạo SQLite và auth secret local riêng, không dùng dữ liệu production. Nếu cổng bị chiếm, xác minh tiến trình trước; không tắt dịch vụ người khác. Nếu quyền chạy script, driver hay dependency lỗi, báo lỗi cụ thể, không vô hiệu hóa bảo mật.

Mở website, đăng ký tài khoản test. Tại terminal thứ hai:
```powershell
Invoke-RestMethod http://127.0.0.1:8100/api/llm/health
Invoke-RestMethod http://127.0.0.1:11437/v1/models
Invoke-RestMethod http://127.0.0.1:11437/lora-adapters
```
Xác nhận archaeologist:final-633, available=true, đúng một adapter scale 1; Chatbox phải nhận câu trả lời từ Qwen thật, không phải static/mock. Không cần cấu hình API AI bên ngoài.

## 5. So sánh Upgrade và Curated
Dừng phiên Final-633 do mình khởi động (Ctrl+C tại terminal của script), kiểm tra cổng đã giải phóng:
```powershell
.\scripts\start-archie-local.ps1 -Model upgrade -WithInference
```
Upgrade dùng cổng 11438. Kiểm thử cùng snapshot, câu hỏi, dẫn chứng và tham số.

Curated đã train 18.975 mẫu, validation 211, test 287; hiện chưa phê duyệt suy luận. Import hai file đã gửi, thay đường dẫn thư mục đầu vào bằng đường dẫn thực tế trên máy Sky:
```powershell
.\scripts\import-curated.ps1 -Incoming 'D:\Archie-model-incoming'
.\scripts\start-archie-local.ps1 -Model curated -InferenceOnly -EvaluateCandidate
```
Cổng 11439 chỉ đánh giá ứng viên. Không tự sửa manifest để bỏ qua phê duyệt. So sánh với Final-633/Upgrade trước khi quyết định đổi model mặc định.

## 6. Checklist nghiệm thu trước 29/12; báo cáo 7/1
- Chọn Git/ZIP được phép chia sẻ, chưa tham gia train, tên archive không gợi ý, không README. Đối chiếu mục đích và tên dự án từ source; ghi rõ file đọc được/bỏ qua.
- Tự nhận diện ít nhất 2 chức năng thực tế, truy vết route/điểm vào -> handler -> view/DB nếu có. Mở đúng file và dòng.
- Bôi đen code, hỏi ngắn; trả lời đúng trọng tâm và dẫn chứng. Khi được hỏi chi tiết mới giải thích đầu vào, xử lý, đầu ra.
- Chatbox hiểu tiếng Việt viết tắt, không dấu và câu hỏi nối tiếp; yêu cầu “mở file đó” phải thực sự mở đúng file/dòng của snapshot.
- Kiến trúc, Graph, ERD, tác động, chất lượng mã và lộ trình đọc có giải thích theo evidence. Nếu không đủ chứng cứ, nói chưa đủ dữ liệu.
- Ghi rõ model, source commit, câu hỏi, đáp án/dẫn chứng đúng-sai, hành động UI, latency, RAM/VRAM và ca chưa đạt. Không dùng loss hoặc test mock thay cho độ chính xác web.
- Giao diện giảm chữ, chi tiết thu gọn. Hướng dẫn thành tour: làm sáng nút, chờ thao tác rồi tiếp, có bỏ qua/quay lại; AI giải thích nếu được hỏi.
- Gửi Ngoan kết quả PASS/FAIL/BLOCKED, log ngắn, ảnh demo. Không triển khai công khai.

Nếu model không lên, báo RAM/VRAM, model alias, endpoint và lỗi cụ thể. Nếu model nhận đúng code nhưng đáp sai, lưu ca lỗi để bổ sung dữ liệu chất lượng. Nếu sai file/dòng hoặc không điều hướng, kiểm tra RAG/công cụ web trước. Không train lại theo quán tính.
