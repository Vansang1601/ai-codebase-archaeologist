# Hai phần AI trong gói

Các lệnh dưới đây dùng PowerShell mở trong thư mục Archaeologist-Demo. Có thể thay py -3 bằng python nếu đang trong môi trường ảo riêng.

## A. Bộ gợi ý nhóm nghiệp vụ đã được huấn luyện

Đây là hồi quy logistic đa lớp, dùng từ và cặp từ được chuẩn hóa, có trọng số IDF và chuẩn hóa L2. Mô hình học từ 216 cụm tiếng Việt và Anh tự soạn, chia đều 18 nhãn. Mỗi lần nhập mã, trình duyệt dự đoán trên URL và tiêu đề view nếu có. Khi chênh lệch điểm giữa hai nhãn dưới 1,45, bộ phân loại trả về dấu hỏi. Điểm này không phải xác suất.

- nhom.txt chứa mỗi nhóm trên một dòng, tách khóa, nhãn và các mẫu bằng dấu |.
- dev.txt là tập dùng khi phát triển. Đã hiệu chỉnh cách xử lý phương thức HTTP sau khi thấy POST bị hiểu nhầm thành bài viết. Tập ktra.txt gồm 44 đầu vào khác dùng cho lần đánh giá cuối, không đưa vào huấn luyện. Cả hai do cùng người soạn, chủ đề và từ vựng có thể trùng.
- ket-qua.csv ghi mọi dự đoán, gồm 3 lần bỏ qua nhãn trong 36 trường hợp thuộc nhóm và 2 lần gán nhãn sai trong 8 trường hợp ngoài nhóm. Kết quả đúng 39/44, trong đó 33/36 thuộc nhóm và 6/8 ngoài nhóm. Đây là kiểm tra nhỏ trên cụm từ. Cần đánh giá tiếp trên nhiều kho chưa thấy.
- model.json chứa hệ số và thông tin đánh giá. Để bổ sung nhãn mới, thêm nhiều ví dụ độc lập có xác nhận, tạo tập kiểm tra mới rồi chạy lại. Không dùng dữ liệu nhạy cảm. Mã gốc và mô hình hiện tại đã có trong tệp ZIP dự phòng.

```powershell
py -3 training/train.py
py -3 src/build.py
py -3 tests/local.py
```

Lệnh đầu ghi lại model.json và ket-qua.csv. Lệnh dựng cập nhật HTML cùng hai ZIP mẫu. Khi sửa nội dung mẫu chạy lại training/prepare.py. Kiểm thử chuẩn không đòi Playwright và bỏ qua ca trình duyệt. Để chạy cả ca đó, cần Node, Playwright và Chromium, sau đó đặt biến môi trường MOCK_BROWSER bằng 1. BROWSER_BIN có thể trỏ tới tệp thực thi Chromium.

## B. Kết nối và đo Qwen

Từ thư mục gói đã đặt ngay cạnh frontend, cần Python 3.9+ và bộ llama.cpp Windows của nhóm trong research. Máy chủ chỉ lắng nghe trên 127.0.0.1. Khi dịch vụ nạp xong chọn Kết nối lại trên trang Tổng quan. Có thể dùng --start base hoặc --start v2 trong lượt khác. Mỗi lượt dừng tiến trình do mình mở bằng Ctrl+C trước khi đổi. Mặc định dùng CPU. Nếu phiên bản llama-server hỗ trợ GPU và có đủ VRAM, có thể điều chỉnh --gpu-layers. Xem --help của chính bản đang cài.

```powershell
py -3 chay.py --start final --project ..
```

Dùng PowerShell thứ hai để đánh giá endpoint được mở bởi lệnh trên. Tệp kết quả phải chưa tồn tại. Lệnh chỉ gọi máy chủ mô hình trên máy này. Nếu có sẵn máy chủ tương thích OpenAI do bạn kiểm soát, dùng py -3 chay.py --model-port PORT với đúng cổng.

```powershell
py -3 training/qwen.py --eval-port 18731 --out final-ket-qua.json
```

Kiểm tra thủ công nội dung, chất lượng và lời từ chối. Mã nguồn đối chiếu ID trích dẫn do mô hình trả về với các đoạn gửi vào, chưa xác minh ngữ nghĩa. Sáu mẫu chỉ dùng thử quy trình. Xem thông tin nạp adapter trong log, không kết luận từ tên dịch vụ.

## C. Huấn luyện adapter Qwen mới, tùy tài nguyên máy

Chưa chạy phép tinh chỉnh Qwen trong gói. Có 18 ví dụ mẫu cho train từ Góc sách và Bài học Java, 6 ví dụ validation từ Lớp học. Các câu trả lời và khoảng mã được biên soạn từ đúng tệp mẫu. Bộ này dùng thử đường ống, quá nhỏ để kết luận chất lượng. Phải bổ sung dữ liệu được nhóm duyệt, dành dự án độc lập cho đánh giá cuối và tránh các bản sao. Có thể dùng tập huấn luyện đã có của nhóm sau khi chuyển đúng cấu trúc seed-train.jsonl. Trường project là khóa chia theo dự án. Mỗi mẫu có question, answer và evidence. Trích dẫn [E1] ứng với phần tử đầu tiên. Loại bí mật, dữ liệu nhận dạng cá nhân và mã không được cấp phép. Đối chiếu từng dòng với bản gốc trước khi dùng.

```powershell
py -3 training/prepare.py
py -3 training/qwen.py
```

Khi có GPU NVIDIA đủ bộ nhớ, checkpoint Qwen2.5-Coder-7B-Instruct dạng Transformers lưu tại máy và môi trường ảo hỗ trợ CUDA, mới chạy phần sau. Cần torch có CUDA, transformers, peft, accelerate, bitsandbytes và safetensors tương thích. Không cài vào môi trường chạy web. Không có lệnh tự tải checkpoint trong gói. Thay giá trị đường dẫn phù hợp. Lệnh đầu huấn luyện thử hai bước. Lệnh sau dùng tập riêng của nhóm, mặc định một lượt qua toàn bộ dữ liệu. Mỗi lần chọn một thư mục kết quả mới.

```powershell
$base = "D:\Models\Qwen2.5-Coder-7B-Instruct"
python training/qwen.py --fit --base $base --steps 2 --out training/thu-01
python training/qwen.py --train training/team-train.jsonl --valid training/team-valid.jsonl
python training/qwen.py --fit --base $base --train training/team-train.jsonl --valid training/team-valid.jsonl --epochs 1 --out training/candidate-01
```

Cấu hình QLoRA 4-bit NF4, rank 8, q_proj và v_proj, tối đa 2.048 token, chỉ tính loss trên câu trả lời. Kết quả gồm adapter PEFT và run.json. Mất điện hoặc hết VRAM giữa lần chạy có thể làm mất tiến độ của script mẫu. Với tập lớn hãy dùng pipeline lưu checkpoint định kỳ của nhóm. Tránh chạy huấn luyện khi đang thuyết trình. Adapter PEFT cần đánh giá riêng và chuyển định dạng tương thích trước khi dùng với llama.cpp. Lệnh 2-QWEN.cmd luôn gọi adapter Final cũ do nhóm cung cấp. Không tự động đổi sang ứng viên.

Tài liệu kỹ thuật tham khảo

- [Máy chủ llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)
- [PEFT và lượng tử hóa](https://huggingface.co/docs/peft/developer_guides/quantization)
