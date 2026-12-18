# Audit LLM giai đoạn 1 — AI Codebase Archaeologist

**Kết luận.** Bộ hiện tại có **339 mẫu duy nhất theo ID**, chia **229 train / 52 validation / 58 test**. Có **15 tệp dùng chung giữa train và validation** khi tính toàn bộ evidence. Hai repository test được giữ riêng khỏi SFT, nhưng có nhãn test sai và chưa có phép đo đầu cuối trên kho mới. Nên sửa bộ dữ liệu và hợp đồng evidence trước khi đầu tư GPU Kaggle. Backend đã có registry dùng chung cho hầu hết đường sinh văn bản. Phân tích tĩnh, phân quyền, đọc snapshot và xác minh cần tiếp tục chạy bằng các thành phần chuyên trách.

## 1. Phạm vi và phương pháp

Audit tại HEAD `656471cdce1e3e037d2cac4671591c0afce60fdb`. Đối chiếu cây source frontend, backend, parser-worker, ORM và migration, research, benchmark, các điểm gọi API và đường triển khai Compose. Đọc từng dòng JSONL bằng Node.js, kiểm cấu trúc, đối chiếu nội dung giữa bản chính và splits, kiểm trùng lặp và so từng evidence với blob Git tại SHA khai báo khi có object. Rà generator theo nhóm tác vụ và kiểm các phản ví dụ đến mã nguồn. Kết quả xác minh nội dung evidence là toàn bộ 339 mẫu. Kết luận đúng/sai về ngữ nghĩa chỉ áp dụng cho các trường hợp có đối chiếu cụ thể. Chưa có hai lượt duyệt độc lập theo từng mệnh đề.

Các kết luận về chức năng là kết quả đọc source. Kiểm tra kiểu TypeScript của frontend bằng `tsc --noEmit --incremental false` đã qua. Python hiện có trong `.venv` trỏ tới interpreter không dùng được, Docker daemon không kết nối được. Chưa chạy suite Python, benchmark suy luận, huấn luyện hoặc thử nghiệm VRAM. Chỉ tạo báo cáo này, không tải trọng số. Các tệp cấu hình môi trường chứa giá trị bí mật nằm ngoài phạm vi đọc và trích dẫn.

## 2. Chức năng website theo đường chạy

| Khu vực | Chức năng có trong source | Đầu mối |
|---|---|---|
| Trang chủ và tài liệu | Nhập GitHub công khai và chọn nhánh, nhập ZIP/thư mục, đóng gói code snippet, mở dự án gần đây; trang giới thiệu, hướng dẫn, tài liệu, hỗ trợ, giao diện Việt/Anh và theme | `frontend/app/HomeHero.tsx`, `frontend/app/{about,guide,docs,support}`, `frontend/lib/i18n.tsx` |
| Đăng nhập và quản trị tài khoản | Đăng ký, đăng nhập, đăng xuất, hồ sơ, liên kết OAuth, magic link theo cấu hình; API cho quản lý phiên, thu hồi phiên, nhật ký tài khoản, GitHub App installations và danh sách repository | `frontend/app/{login,profile}`, `backend/app/auth_routes.py:163` |
| Thư viện và vòng đời | Danh sách, tìm/lọc, gắn thẻ, đổi thông tin repository, thùng rác, khôi phục, xóa vĩnh viễn và làm trống thùng rác; chia sẻ bằng token, tạo lại và thu hồi; đồng bộ, dừng, tiếp tục, trạng thái và log job qua SSE | `frontend/app/library/RepositoryLibrary.tsx`, `frontend/app/repos/[id]/page.tsx`, `backend/app/main.py:189`, `:791`, `:3102` |
| Tổng quan và kiến trúc | Mục đích, ngôn ngữ, công nghệ qua manifest và cấu hình, phân nhóm thành phần, bản đồ tệp, UI preview, tóm tắt chức năng, nguồn dẫn và bản AI bổ sung | `ProjectSummary.tsx`, `FileMap.tsx`, `backend/app/main.py:952`, `:2083`, `project_overview.py` |
| Khám phá source và chỉnh sửa | Cây tệp, xem mã và dòng theo snapshot, tìm/chọn đoạn mã, giải thích vùng chọn; nhập thay thế thủ công hoặc nhận đề xuất AI, xem diff, xác nhận áp dụng vào nháp, tải tệp, patch hoặc ZIP chỉnh sửa | `RepoPanels.tsx`, `CodeEdit.tsx`, `backend/app/main.py:2301`, `:2440`, `:2465` |
| Chức năng, API và luồng | Bản đồ feature-evidence, route và handler, bằng chứng UI/client → API → backend khi nhận diện được, giải thích một luồng; mở trực tiếp evidence tại tệp/dòng | `FeatureEvidencePanel.tsx`, `static_features.py`, `essential_intel.py:175`, `main.py:2951`, `:3175` |
| Database và ERD | Nhận diện bảng/cột/PK/FK và quan hệ từ tệp được hỗ trợ, trình bày nhóm thực thể, mở nguồn chứng minh | `ErdStudio.tsx`, `erd_extractor.py`, `main.py:3334` |
| Phụ thuộc và impact | Đồ thị tệp/module, chọn node, truy ngược tệp phụ thuộc theo độ sâu; Change Lab, giải thích impact, kế hoạch cải tiến và ghi chú dẫn chứng theo snapshot | `DependencyMap.tsx`, `DiscoveryStudio.tsx`, `change_planner.py`, `main.py:2640`, `:2995` |
| Git và lịch sử | Timeline commit, tác giả, số liệu thay đổi, nhánh, PR thu thập qua GitHub, so snapshot; webhook GitHub và chỉ số vận hành qua API | `RepoPanels.tsx:1082`, `worker/{git_ops,pr_metadata,pipeline}.py`, `main.py:2493`, `:2801`, `:3244` |
| Chất lượng, bàn giao, bảo mật | Findings tĩnh (tệp/hàm lớn, complexity Python, dấu hiệu trùng, coupling, cycle và mẫu rủi ro), onboarding pack, security audit, đối chiếu tài liệu, coverage của phân tích và giải thích AI theo tác vụ | `EssentialToolkitPanel.tsx`, `worker/findings.py`, `essential_intel.py`, `main.py:3137` |
| Báo cáo | Xem trước, chọn mẫu/mục và xuất Markdown, DOCX, PDF theo đường report; có route DOCX riêng; xuất dự án đã chỉnh sửa là đường ZIP riêng | `ReportExportModal.tsx`, `report_builder.py`, `main.py:2553`, `:2891` |
| Chatbox và hỏi đáp | Archie toàn cục, chọn dự án và chế độ Auto/Web/Repo, dẫn đường allowlist, chat chung, RAG theo dự án, stream, evidence, lịch sử/xóa lịch sử; Ask trong workspace gọi endpoint questions riêng | `ChatProvider.tsx`, `chat/ChatWidget.tsx`, `website_agent.py`, `chat_router.py`, `main.py:2350` |
| Research | Chọn/import kho đã phân tích, tạo candidate code + ngữ cảnh, duyệt, split preview và xuất JSONL; deep audit theo repository; script offline đóng gói thêm CSV/XLSX/HTML | `frontend/app/research/page.tsx`, `frontend/app/ai-research/page.tsx`, `research_router.py`, `export_dataset_packages.py` |

Các định nghĩa route, DTO, config và auth policy cần được xem cùng UI. Chẳng hạn API cho phiên/GitHub App có trong backend. Bảng trên chỉ xác nhận có entry point trong source, không suy ra mọi API đều có nút riêng hoặc mọi provider đã cấu hình.

### Đường dữ liệu và giới hạn

- Next.js 15/React 19 dùng `frontend/lib/api.ts` để gọi FastAPI. GitHub đi qua job do worker nhận, clone/ref, scan, parse, tạo symbols/imports, resolve phụ thuộc, chunk, vector, findings, lấy lịch sử/PR và công bố snapshot. ZIP/thư mục/snippet có luồng ingest riêng trong `main.py:444`. Worker quét theo giới hạn cấu hình. Mức phân tích cú pháp sâu tập trung Python và JS/TS, với fallbacks heuristic. Parser tĩnh có thể bỏ sót route được đăng ký động, phụ thuộc gián tiếp và framework ngoài phạm vi detector.
- PostgreSQL 16 lưu repository, snapshot và job; snapshot gắn code files, symbols, dependencies, chunks và findings; repository gắn commits, stats và PR; còn có chat, evidence notes, user, auth accounts, tenants/members, installations, sessions, audit log. ORM chính có 13 bảng nghiệp vụ và 7 bảng auth; worker khai báo lại 11 bảng dùng chung. Vector của chunk đang lưu dạng JSON; retrieval đọc một tập chunk và xếp hạng phía ứng dụng. ERD của dự án nhập là một kết quả phân tích source độc lập với schema PostgreSQL của website.
- Startup có `create_all`, logic tương thích schema và áp dụng V006 PostgreSQL trực tiếp. Có migration V001–V006 trong source. Cần kiểm schema của DB sạch và DB nâng cấp bằng một quy trình version hóa, nhất là khi API và worker phụ thuộc cùng cột/chỉ mục.
- Findings và coverage mô tả tín hiệu tĩnh/mức nhận diện. Chức năng chỉnh sửa hiện kiểm phạm vi và cú pháp AST với Python, trả diff và cho người dùng xác nhận bản nháp. Chưa có kết quả chạy test sau sửa, profiling hiệu năng hoặc xác minh lỗi runtime qua tính năng này.

## 3. Kiểm kê và chất lượng dataset

| Tác vụ | Train | Validation | Test | Tổng |
|---|---:|---:|---:|---:|
| Giải thích code + mô tả | 99 | 23 | 18 | 140 |
| Đối chiếu tài liệu | 7 | 1 | 4 | 12 |
| Giải thích luồng | 7 | 7 | 11 | 25 |
| Impact analysis | 35 | 4 | 5 | 44 |
| Giải thích snippet | 9 | 6 | 6 | 21 |
| Từ chối vì thiếu evidence | 14 | 0 | 5 | 19 |
| Tổng quan | 4 | 8 | 8 | 20 |
| Schema/ERD | 37 | 3 | 0 | 40 |
| Security audit | 17 | 0 | 1 | 18 |
| **Tổng** | **229** | **52** | **58** | **339** |

| Dự án | Train | Validation | Test | Tổng | Evidence khớp Git / tổng |
|---|---:|---:|---:|---:|---:|
| AI-Codebase-Archaeologist | 84 | 19 | 0 | 103 | 206/206 |
| Flask | 56 | 13 | 0 | 69 | 138/138 |
| Click | 54 | 11 | 0 | 65 | 130/130 |
| RepairFlowAI | 20 | 6 | 0 | 26 | 0/52 kiểm được |
| WebQuanLiTiemBanh | 15 | 3 | 0 | 18 | 0/36 kiểm được |
| 2048 | 0 | 0 | 35 | 35 | 70/70 |
| RealWorld | 0 | 0 | 23 | 23 | 46/46 |

- `data/reviewed.jsonl` bằng hợp của ba split theo cả ID và nội dung. Bốn bản trong `outputs/dataset_for_advisor/` khớp SHA-256 từng tệp tương ứng. `reviewed_base_94.jsonl` có 94 ID đều nằm trong 339. `candidates.jsonl` có 56 dòng chưa duyệt, câu trả lời trống, ngoài tập huấn luyện. Không cộng các bản sao và candidate vào 339.
- Cả 339 đều parse được và thỏa kiểm tra cấu trúc được tái hiện từ validator (SHA, license có giá trị, cờ review, hai evidence, số dòng, citation trong phạm vi). **590/678 đoạn**, tương ứng **295/339 mẫu**, khớp chính xác blob và dòng sau chuẩn hóa xuống dòng. **88 đoạn trong 44 mẫu** thuộc hai nguồn local-study thiếu snapshot để tái xác minh. Trong 590 đoạn có thể đối chiếu, không thấy lệch nội dung. Cần lấy lại snapshot có checksum, giấy phép/quyền sử dụng và quy trình lọc dữ liệu riêng tư trước khi đưa 44 mẫu lên Kaggle.
- Phân bố source mode: 189 GitHub kèm README, 69 code + dependency, 60 ZIP/thư mục không README, 21 inline snippet. Đây là nhãn dataset. Chúng chưa chứng minh từng đường nhập liệu được chạy khi tạo mẫu. DNA source của Archaeologist trong dataset ở SHA `7010f3e`, còn audit ở `656471c`.
- Có **0 ID trùng**, **0 payload trùng nguyên bộ instruction/answer/evidence**, **124 dòng lặp instruction** sau chuẩn hóa hoa thường và khoảng trắng (215 instruction khác nhau), **1 answer lặp** theo cùng tiêu chí (cặp `4e2261c98c0932d6d0b6caa4` và `dd8b46d029b9450b4138fbdb`). Lặp instruction có thể hợp lý khi áp dụng cùng câu hỏi cho nhiều kho. Cần phân cụm theo template, evidence gần trùng và project family để tránh điểm cao do học mẫu câu.
- Train/validation chia sẻ **5 repo**, **0** đường dẫn E1 và **15** cặp repository/path xét toàn bộ evidence, trong đó có README Flask/Click, `src/flask/app.py`, `backend/app/chat_router.py`, `frontend/lib/api.ts` và schema SQL của dự án tiệm bánh. Có **10 đoạn trích trùng nguyên văn sau chuẩn hóa**. Train/test và validation/test đều có **0 repo, 0 tệp, 0 đoạn trích trùng** theo phép đo này, mỗi cặp vẫn có **6 instruction giống nhau**. Train/validation có **8 instruction giống nhau**. Chưa đo đầy đủ near-duplicate xuyên fork hoặc công khai trong pretraining. Giữ nguyên test hiện tại để truy vết, sửa nhãn dưới phiên bản mới, thêm holdout kín để công bố kết quả.

### Mẫu đúng, mẫu sai và mẫu thiếu bằng chứng

| Trạng thái | Mẫu hoặc nhóm | Kết luận |
|---|---|---|
| Bằng chứng và khẳng định cốt lõi khớp | `b6e52816d4fb9f5c4e64e799` (2048) | `application.js` gọi `requestAnimationFrame` và khởi tạo `GameManager`; đoạn thứ hai cung cấp định nghĩa constructor. Giữ phạm vi kết luận ở đoạn quan sát được. |
| Có bằng chứng phụ thuộc cụ thể | `37d396ca04a80c053a22b970` (RealWorld) | Import helper auth xuất hiện trực tiếp trong spec. Kết luận tệp spec cần rà khi đổi interface là phù hợp; kết quả test vẫn chưa được đo. |
| Sai quan hệ trực tiếp | `71cfc8bc8133a47ca4ef9c31`, `4c80550847e76637a6d79de1` (test) | Hai câu khẳng định import trực tiếp. Đọc imports và tìm tại commit gốc không thấy cạnh được nêu. Trường hợp config Playwright cần bằng chứng nối qua config thực tế nếu muốn kết luận gián tiếp. |
| Sai phân loại chức năng và lặp đáp án | `4e2261c98c0932d6d0b6caa4`, `dd8b46d029b9450b4138fbdb` (train) | `stream_with_context` giữ request context cho generator. Nhãn mô tả nó như cơ chế kiểm soát đầu vào/quyền; đoạn trích không chứng minh điều đó. |
| Thiếu evidence cho phía gọi | `99375a5748acc3bedc562c9c` | Handler magic-link có trong E1; E2 chỉ ở phần đầu API client, không chứa luồng gọi endpoint verify. Mẫu generator lấy slice đầu tệp khi không tìm thấy client. |
| Sai hợp đồng output | 10 mẫu overview yêu cầu JSON | Đáp án có object JSON và thêm hậu tố dẫn nguồn ngoài object. JSON parser trực tiếp sẽ lỗi. Số lượng feature mẫu chỉ một; chưa đủ mục tiêu kiểm kê tính năng. |
| Cần tái duyệt theo mệnh đề | Nhóm docs drift, flow, security, ERD | Trích README 8–16 dòng không chứng minh vắng thông tin trên cả tài liệu. AST lấy calls trên cả hàm trong khi evidence có thể cắt ở đầu. Tên spec/detector không chứng minh kiểm thử từng hành vi đã chạy. Cần scope và evidence đủ cho từng kết luận. |

`build_full_web_dataset.py:99` tự gắn `reviewed: true` cho mẫu sinh từ template. 94 dòng gốc được giữ lại, 245 dòng còn lại cần trace phiếu duyệt trước khi xem là human-reviewed. Khớp blob và citation hợp lệ chỉ xác nhận xuất xứ/định dạng. Chưa chốt tỷ lệ câu trả lời đúng tuyệt đối trên 339 dòng. Giai đoạn làm sạch nên ghi `accepted`, `corrected`, `insufficient`, `rejected` hoặc `provenance_pending` theo từng ID, kèm người duyệt và lý do. Với mỗi mệnh đề hãy kiểm đúng tệp, đúng dòng, đủ phạm vi và phân biệt quan sát với suy luận.

## 4. Một LLM cho website và Chatbox

`backend/app/llm/registry.py` cấp client chung. `chat_provider.py` bọc cùng registry cho chat chung; chat dự án gọi registry trực tiếp. Questions, inspect-selection, AI task, đề xuất sửa và phần tổng hợp overview dùng các hàm trong `llm/__init__.py`. Có thể dùng cùng model tag Ollama qua endpoint OpenAI-compatible. Khi API chạy trong Docker, địa chỉ phải truy cập được từ container. `LLM_PROVIDER=custom` chỉ trả thông báo placeholder. UI/API có đường fallback mock hoặc static theo tính năng, cần đo và hiển thị trạng thái suy luận rõ ràng.

Đề xuất giữ một dịch vụ sinh văn bản, với route tác vụ và schema riêng cho chat, tổng quan, giải thích, tìm evidence, impact và bản nháp sửa. Đưa facts tĩnh và phiên làm việc đã xác thực vào prompt theo scope repository, snapshot và quyền. Chatbox có thể đề xuất điều hướng hoặc yêu cầu phân tích từ allowlist. FastAPI tiếp tục kiểm tra quyền, thực thi truy vấn tĩnh và xác nhận hành động. Tách thông tin tool trả về khỏi chỉ dẫn hệ thống. Embedding có thể giữ riêng để chọn mô hình phù hợp retrieval. Không cần mô hình sinh văn bản để quyết định đăng nhập, xóa, chia sẻ hoặc ghi dữ liệu.

| Đường xử lý | Hiện trạng và việc cần kiểm |
|---|---|
| Short query và tiếng Việt | `website_agent.norm` bỏ dấu và đổi đ nhưng dùng bộ alias và dấu hiệu điều hướng cố định. `classify_intent` dùng từ khóa nguyên dấu; bộ xếp hạng có lớp chuẩn hóa riêng, hash/tokenizer ban đầu dùng regex ASCII. Không có alias rõ cho các truy vấn rất ngắn như **web j**, **cn**, **db**, **erd**, **fix**. Các câu **ở đâu**, **sao v**, **sửa đi** cần resolve đối tượng từ lượt trước hoặc vùng chọn. Quy tắc hiện tại không thực hiện bước này trước retrieval. |
| Hội thoại | Widget truyền lịch sử. Chat dự án thêm tối đa sáu message gần nhất vào prompt, còn retrieve/intent dựa trên câu hiện tại. Chat chung dựng lịch sử rồi bỏ toàn bộ ngay trước gọi model để tránh mang ngữ cảnh dự án sang. Ask trong `RepoPanels.tsx:622` chỉ gửi câu hiện tại dù schema backend có history. |
| Snapshot và citation | Chatbox dùng snapshot ready mới nhất thay vì tham số snapshot có kiểu rõ như Questions. Prompt có thể nhận metadata từ client. Chat cắt nội dung evidence còn 800 ký tự trong khi range hiển thị có thể dài hơn; `grounded` dựa trên citation ID hợp lệ. AI task có heuristic kiểm claim và một số fallback, cần chung tiêu chuẩn. |
| Chỉnh sửa và cấu hình | `code-edit` kiểm trực tiếp settings môi trường trước khi gọi provider, nên override runtime ở registry có thể không được chấp nhận. Preview/syntax-check hiện hỗ trợ bản nháp; cần khóa với SHA và hash tệp gốc để nhận diện xung đột. |

**Kết quả kiểm phạm vi năng lực.** Cả 339 dòng đều là một lượt, không có trường history/messages. Sau chuẩn hóa dấu không có mẫu nào trùng chính xác 10 câu ngắn được yêu cầu. Instruction ngắn nhất có 19 token tách bằng khoảng trắng. Chưa có số đo typo, bỏ dấu hay nhiều lượt. Thử nghiệm tiếp theo cần kiểm trên cả Auto/Web/Repo, trạng thái có/không repo, snapshot cũ/mới, câu viết sai và cặp thoại có/không đối tượng tham chiếu. Đo intent accuracy, tỷ lệ hỏi lại đúng, snapshot accuracy và claim có citation đúng.

**Kho chưa xuất hiện trong train.** 2048 và RealWorld đều độc lập theo repository và 116 evidence của test khớp blob. RealWorld ở đây thiên về đặc tả và test, không đại diện đầy đủ ứng dụng chạy thật; test có 0 ERD và chỉ 1 security audit. Đây là tập đánh giá đọc evidence có sẵn. Vòng đầu cuối cần nhập kho chưa thấy qua GitHub, ZIP và thư mục, tạo snapshot, đo retrieval trước khi đo câu trả lời. Cần thêm kho có code ứng dụng thật, schema/migration, lịch sử commit, PR và bộ test có thể kiểm chứng. Báo điểm theo repository và tác vụ kèm số mẫu.

| Tình huống kiểm thử đề xuất | Hành vi cần chấm |
|---|---|
| **web j**, **cn**, **db**, **erd** trong workspace đang chọn | Chọn đúng tác vụ tổng quan, stack, database hoặc ERD. Câu trả lời chỉ ra snapshot và dẫn tới bằng chứng tương ứng. Khi không có kho, làm rõ người dùng đang hỏi về chính website hay muốn phân tích dự án. |
| **ở đâu**, **sao v** sau câu trả lời nêu một finding | Giữ đúng finding và SHA, trả vị trí hoặc giải thích nguyên nhân với mức chắc chắn. Nếu lượt trước nêu nhiều finding, hỏi rõ đối tượng. |
| **fix**, **sửa đi**, **tối ưu**, **đánh giá** sau khi chọn vùng mã | Dùng vùng chọn và mục tiêu từ các lượt trước. Với đề xuất sửa, trả bản nháp và trạng thái kiểm tra thật. Với tối ưu, tách giả thuyết tĩnh khỏi đo hiệu năng. |
| Cùng một ý với dấu, không dấu, viết tắt và sai chính tả | So kết quả intent, recall evidence và tỷ lệ hỏi lại trên cùng nguồn. Dùng câu người dùng thực đã được phép sử dụng và ẩn danh. |
| Chuyển repo hoặc chuyển Auto → Web giữa cuộc trò chuyện | Không đưa evidence hoặc đối tượng dự án cũ vào prompt ngoài scope. Khi quay lại repo, khôi phục đúng phiên và snapshot. |

## 5. Năng lực còn thiếu và nợ kỹ thuật cần xử lý

| Hạng mục | Mức bao phủ và hành động |
|---|---|
| Mục đích, tính năng, kiến trúc, công nghệ | Overview có 20 mẫu, train chỉ 4. Thiếu kiểm kê đa mô-đun, đối chiếu framework từ lockfile/manifest và giải thích ranh giới triển khai. Dùng ground truth route, UI, worker và config với coverage và citation theo feature. |
| DB, ERD, API, luồng | Có 40 schema và 25 flow, nhưng thiếu ERD held-out, luồng nhiều bước và phân biệt contract với runtime. Cần đối sánh bảng, cột, PK/FK, cạnh và từng hop. |
| Dependencies, Git/commit/PR, impact | Impact hiện thiên về cạnh trực tiếp. Thiếu tác vụ rõ ràng về Git/PR, diff theo snapshot, tác động gián tiếp và kết luận có mức tin cậy. |
| Lỗi, vị trí, nguyên nhân, bản sửa | Chưa có nhãn riêng cho chẩn đoán và kiểm chứng fix. Dùng lỗi từ thay đổi có nguồn và test thật trong workspace cách ly; báo rõ status của từng bước. Dữ liệu bảo mật tập trung vào rà soát và khắc phục phòng thủ. |
| Chất lượng, hiệu năng, nợ kỹ thuật, refactor | Chưa có benchmark chuyên biệt. Cần mẫu có tín hiệu linter/test/profile thực, baseline, ràng buộc tương thích và kết quả so sánh. |
| Security, docs drift, từ chối | Có nhóm nhỏ, security không có validation, docs drift chỉ 12. Cần chứng cứ theo mệnh đề, negative controls, policy dữ liệu nhạy cảm và phân biệt tín hiệu tĩnh với xác nhận. |
| Chatbox, hướng dẫn, onboarding, tác vụ đặc biệt | Thiếu intent routing, đa lượt, câu ngắn, hỗ trợ song ngữ, điều hướng theo quyền, evidence notebook, export/report, giải thích kết quả coverage và hỗ trợ import thất bại. Các tác vụ ghi dữ liệu cần giữ xác nhận qua giao diện. |

| Ưu tiên | Phát hiện trong source | Hướng xử lý |
|---|---|---|
| P0 | Validator/split nhìn E1; generator tự đặt review. Test có nhãn sai. | Đóng băng snapshot và manifest, review theo ID, split theo repo/family và kiểm tất cả evidence, khử template leakage. |
| P0 | Claim/citation semantics và snapshot khác nhau giữa Chatbox, Questions và AI task. | Dùng chung hợp đồng evidence, provenance, trạng thái trả lời và phạm vi snapshot; chấm đúng từng claim. |
| P1 | Có nhiều lớp phân loại intent, fallback và prompt. Navigation registry và allowlist khai báo danh sách song song. | Gộp registry theo tác vụ và nguồn dữ liệu route, dùng follow-up resolution và chuẩn hóa ngôn ngữ trước retrieval. |
| P1 | Ingest ZIP và GitHub có đường riêng. Backend/worker cùng có ORM, hash/semantic vector và xử lý import alias. Các bộ dò route xuất hiện ở `static_features.py`, `project_overview.py` và `essential_intel.py`. | Khóa hành vi qua test snapshot tương đương trước khi hợp nhất phần thực sự trùng. Ưu tiên migration chung, parser adapters và vector contract có version. |
| P1 | Retrieval chỉ lấy tối đa 1.800 chunk theo ID rồi mới lọc/xếp hạng, semantic bị hạ về hash khi index chưa đồng nhất. Cắt context theo ký tự có thể loại bỏ evidence quyết định. | Đo recall trên repo lớn; bổ sung index phiên bản hóa, chọn ứng viên theo truy vấn, cắt theo token và sinh excerpt đúng range. |
| P1 | `main.py` gom ingest, summary, API, preview và export; có hai đường xuất DOCX. | Tách trách nhiệm theo router/service sau khi đối chiếu nơi gọi và hợp đồng cũ; giữ route tương thích. |
| P1 | Nội dung repository/chat là input chưa tin cậy, evidence có thể chứa bí mật hoặc lệnh giả. | Redact trước lưu/xuất/provider, gắn scope và nguồn, áp quyền ngoài LLM, kiểm tra input/output. Giữ các phép đo và log không chứa credential. |
| P2 | Benchmark offline nhận các chunk cho sẵn, model eval dùng evidence thật được cấp trước. | Thêm benchmark endpoint qua snapshot và đo retrieval độc lập. Theo dõi tỷ lệ lỗi provider, fallback, P50/P95 latency và reference coverage. |

## 6. Script huấn luyện, đánh giá và xuất

| Thành phần | Kết quả đọc source |
|---|---|
| `prepare_dataset.py`, `two_repos.py`, `build_full_web_dataset.py` | Có ba giao thức khác nhau: split theo repo, nhóm cùng file cho hai repo, và giữ hai repo test riêng trong bộ 339. Manifest `repositories.json` chỉ có Flask/Click. Cần manifest đủ bảy repo, revision/license, nguồn snapshot local, hash và thống nhất schema. Dry-run của trainer chỉ soi khóa E1 và yêu cầu ít nhất hai repo mỗi split; không tự kiểm repo test disjoint. |
| `train_lora.py` | NF4 4-bit, double quantization, LoRA r=16/alpha=32/all-linear, batch 1, tích lũy 8, checkpointing, FP16/BF16 theo GPU, assistant-only loss, resume, early stopping, log. Mẫu quá context bị bỏ, cần đếm theo tác vụ và split. Mã chỉ dùng instruction + evidence + answer, bỏ `structured_output` (50 dòng có trường này), task metadata và history. Cần khóa tokenizer template với phiên bản library, kiểm token mask/EOS và số token target. Với 1 epoch, early stopping mặc định hầu như không giúp chọn điểm dừng. |
| `evaluate_model.py` | Gọi Ollama local `/api/chat` cố định, dùng gold evidence, temperature 0, seed 42, lưu output/time/error, kiểm citation IDs và heuristic tùy import. `human_groundedness` luôn chờ đánh giá. Điểm citation không đo tính đúng; phải tách response lỗi khỏi response sai và chuẩn hóa template/options giữa các model. |
| `evaluate_retrieval.py`, `benchmarks/` | Có benchmark offline và runner; chạy với nhãn/retrieved context riêng mới phân biệt lỗi retrieval với lỗi generation. Kết quả ghi trước đây trong tài liệu không được tính là phép chạy audit này. |
| `merge_adapter.py` | Đọc model/revision từ `run-config.json`, nạp base FP16 trên CPU, merge an toàn và ghi safetensors cùng tokenizer. Cần lưu đủ metadata và smoke test base+adapter so với merged. Cỡ trọng số FP16 của 7B vào khoảng 14–16 GB trước overhead; merge và chuyển đổi cần đo RAM và đĩa, tốt nhất chạy phiên CPU riêng. |
| Notebook, archive và export | Notebook và README hiện hướng tới **Qwen3-4B trên Colab**. GGUF được chuyển/quantize bằng llama.cpp theo hướng dẫn, chưa có script export khép kín trong repo. `Modelfile.example` trỏ tên GGUF tương đối; notebook xuất vào đường dẫn khác. `archaeologist-colab.zip` có splits và research scripts nhưng thiếu reviewed, notebook và các module backend tùy chọn cho claim grounding. `export_dataset_packages.py` xuất dữ liệu cho người duyệt. |

## 7. Pipeline Kaggle GPU miễn phí

1. **Khóa dữ liệu trước khi xin GPU.** Sửa/quarantine các ID đã nêu, tái kiểm 44 dòng local-study và các JSON target, bổ sung provenance cho từng mẫu. Tách theo project family trước rồi kiểm SHA, mọi path, hash đoạn trích và near-duplicate. Giữ cùng cụm template hoặc cùng thay đổi Git trong một split khi có thể. Tạo validation theo repo độc lập đủ nhóm tác vụ, giữ test kín và một bộ hồi quy riêng cho website. Chỉ đưa dữ liệu có quyền và đã lọc bí mật lên Kaggle. Lưu manifest và SHA-256 cùng artifact.
2. **Đặt baseline trước SFT.** Dùng cùng Qwen2.5-Coder-7B-Instruct, revision, template, prompt và nhiệt độ cho base, base+RAG và adapter+RAG. Kèm baseline tĩnh. Chạy một bảng với gold evidence và một bảng đầu cuối sau ingest. Chấm recall@k/MRR, factuality theo claim, citation precision/recall, abstention, intent accuracy, JSON validity, feature/API/ERD/impact precision-recall, tỷ lệ patch hợp lệ và test thực tế, độ trễ và tỷ lệ lỗi. Ghi số mẫu và rubric theo tác vụ. [Model card Qwen2.5-Coder-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct)
3. **Tạo notebook Kaggle từ trainer hiện tại.** Pin revision 40 ký tự và lock Torch/Transformers/PEFT/Accelerate/bitsandbytes/datasets theo CUDA của runtime. Chọn accelerator theo tài khoản và quota trong Settings. Với T4 x2, script hiện map model vào GPU 0, nên lập ngân sách VRAM theo một GPU. Kaggle đã thông báo ngừng P100 từ 15/09/2026. Chạy dry-run CPU và smoke test vài bước trên GPU trước vòng đầy đủ. [Kaggle Notebooks](https://www.kaggle.com/docs/notebooks) · [Thông báo vòng đời P100](https://www.kaggle.com/product-announcements/735239)
4. **Vòng SFT pilot.** Bắt đầu NF4 + double quant, FP16 trên T4, batch 1, accumulation 8, max length 1.024, r=16/alpha=32 và learning rate 1e-4 như trainer. Chạy 1 epoch pilot, ghi tỷ lệ loại mẫu dài và peak VRAM. Chỉ tăng length lên 2.048 hoặc chạy epoch tiếp khi số liệu VRAM, validation loss và metric groundedness cho phép. Đặt checkpoint/nhật ký trong output notebook, lưu adapter, tokenizer, run config, manifest, revision, CUDA và seed. Nếu bị giới hạn thời gian thì xuất checkpoint và resume cùng cấu hình.
5. **Đánh giá và xuất có truy vết.** Chọn checkpoint theo validation rồi đo test sau khi khóa cấu hình. So sánh base với adapter theo từng tác vụ và nhóm repo, giữ cả lỗi và câu từ chối. Merge CPU vào đúng base revision, pin llama.cpp, chuyển GGUF F16 rồi lượng tử Q4_K_M, xác nhận template/EOS giữa Hugging Face, GGUF và Ollama. Đối chiếu chất lượng trước/sau lượng tử trên cùng câu hỏi. Lưu hash cho adapter, merged và GGUF. [Ollama Import](https://docs.ollama.com/import)
6. **Tích hợp thí điểm Windows.** Q4_K_M chính thức có tệp khoảng 4,68 GB, vượt 4 GB VRAM trước khi tính KV cache và runtime. Đo CPU/GPU offload, RAM hệ thống, context 1.024–2.048, latency và concurrent request trên RTX 3050. Nếu không đạt ngân sách phục vụ, dùng biến thể nhỏ hơn làm baseline có đo riêng hoặc phục vụ 7B trên máy khác. Kiểm đủ chat, overview, AI task, inspect, đề xuất diff và fallback bằng cùng model tag qua provider OpenAI-compatible. [Kích thước GGUF chính thức](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct-GGUF/tree/main)

**Tiêu chí chuyển giai đoạn.** Dataset có provenance kiểm lại được, test đã sửa nhãn và không rò evidence, các tác vụ trọng yếu có holdout phù hợp, báo cáo baseline/adapter có dự đoán và lỗi thực, bản GGUF giữ chất lượng sau lượng tử, và runtime cải thiện theo cả metric chất lượng lẫn giới hạn bộ nhớ/độ trễ đã thống nhất. Hiện đủ cơ sở để lập pilot sau khi sửa dữ liệu. Chưa có số đo để kết luận mô hình đã mạnh hơn baseline hoặc có thể phục vụ đầy đủ website trong 4 GB VRAM.
