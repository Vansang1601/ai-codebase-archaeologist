# Huấn luyện Archaeologist Intelligence V1 trên Kaggle

## Dataset V2 và notebook Full Training

Mở `Archaeologist_Full_Training_Kaggle.ipynb`, gắn `kaggle_training_bundle_v2.zip` qua Add Input ở chế độ riêng tư, chọn **Tesla T4 x2** và bật Internet. Notebook dùng GPU 0 và output `/kaggle/working/archaeologist_v2_run`.

| Cell | Thao tác V2 |
|---:|---|
| 1 | Kiểm kê GPU và chạy tensor FP16 trên đúng một GPU được expose. |
| 2 | Chọn gói V2 và output. Cài `RESUME_FROM_OUTPUT` nếu có checkpoint từ output Kaggle đã lưu. |
| 3 | Giải nén. Giữ Torch và stack hiện có. Nếu thiếu hoặc bitsandbytes quá cũ, cài riêng 0.49.0 với `--no-deps`. Chạy NF4 FP16 forward/backward thật trước khi tải model. |
| 4 | Xác minh checksum V2 và ghim SHA base. |
| 5 | Chạy strict dataset validation. |
| 6 | Kiểm tokenizer, mask loss assistant và EOS, tính context trên dữ liệu V2, lưu run identity kèm versions. |
| 7 | Kiểm tải Qwen 7B 4-bit và suy luận một câu validation. |
| 8 | Chạy baseline A/B trên validation. |
| 9 | Tạo cấu hình QLoRA và kiểm identity/copy checkpoint nếu resume. |
| 10 | Chạy optimizer step smoke, kiểm trọng số LoRA thay đổi và checkpoint resumable, in VRAM/T4 FP16 và thời gian đo. |
| 11 | Xác nhận ước lượng dựa trên smoke phù hợp hạn mức đặt ở `GPU_BUDGET_MINUTES`. Chạy một epoch trên toàn tập train V2, checkpoint mỗi hai optimizer step. |
| 12 | Xác nhận checkpoint và tải output hoặc lưu Kaggle version. |
| 13 | Resume checkpoint đầy đủ mới nhất. Khi đổi session, gắn output V2 cũ, chạy các cell chuẩn bị, rồi quay lại cell này. |
| 14 | Đo base và adapter trên test đã giữ kín khỏi train, lưu dự đoán và metric theo tác vụ. |
| 15 | Xuất adapter, tokenizer, log, cấu hình và SHA-256. |
| 16 | Merge FP16 trên CPU nếu đủ RAM/đĩa; chuyển GGUF và import Ollama theo phần bên dưới. |

Cấu hình 0.49.0 có wheel Linux CUDA 13.0 cho sm75. Kiểm thực tế vẫn do cell 3 và 10 quyết định. GPU thứ hai để dự phòng cho tới khi xác minh distributed. [Bảng build bitsandbytes](https://huggingface.co/docs/bitsandbytes/v0.49.0/installation) · [Transformers Trainer](https://huggingface.co/docs/transformers/v5.20.2/en/main_classes/trainer)

## Notebook pilot để tái lập

Kaggle là môi trường chính. Mở `research/Archaeologist_Training_Kaggle.ipynb`, gắn `kaggle_training_bundle.zip` qua một Kaggle Dataset riêng tư, bật Internet, chọn **GPU T4 x2**. Input và output cần gắn bằng tính năng Add Input. Hai GPU được nhận diện bởi `nvidia-smi`. Lượt chạy này đặt `CUDA_VISIBLE_DEVICES=0` cho mỗi process huấn luyện. [Kaggle Notebooks](https://www.kaggle.com/docs/notebooks)

| Cell | Chạy trên Kaggle |
|---:|---|
| 1 | Liệt kê GPU vật lý, giới hạn runtime vào GPU 0, chạy phép thử CUDA FP16. |
| 2 | Tìm ZIP đã gắn dưới `/kaggle/input`. Cài `BUNDLE_OVERRIDE` nếu có nhiều bản. Kết quả vào `/kaggle/working/archaeologist_run`. |
| 3 | Giải nén bundle vào working và cài dependency đã pin. |
| 4 | Kiểm SHA-256 của dataset và dùng revision base cố định. |
| 5 | Chạy validator CPU, xác minh split theo repository, nhóm nguồn, path và mọi đoạn evidence. |
| 6 | Chạy chat template thật, xác minh first token mask, assistant EOS và giới hạn sequence. |
| 7 | Nạp Qwen NF4 trên T4 rồi thử một dự đoán validation. |
| 8 | Chạy baseline A/B trên validation, lưu dự đoán và chỉ số thật. |
| 9 | Chốt tham số QLoRA. Khi cần khôi phục phiên khác, đặt `RESUME_FROM_OUTPUT` ở cell 2 trỏ tới output đính kèm chứa `identity.json` và `main/`. Cell này kiểm identity rồi sao chép checkpoint vào working. |
| 10 | Chạy một optimizer step smoke trên một T4. Kiểm adapter thực tế trong thư mục smoke. |
| 11 | Chạy một epoch, lưu checkpoint mỗi hai optimizer step. Nếu đã có checkpoint chưa hoàn tất, chuyển cell 13 để resume. |
| 12 | Kiểm danh sách checkpoint. Tải output về hoặc dùng Save Version để lưu `/kaggle/working`. File chưa được lưu vào output có thể mất khi phiên kết thúc. |
| 13 | Resume từ checkpoint có trainer state và optimizer. Khi khởi động phiên mới, chạy cell 1–9 với output cũ đã gắn rồi chạy cell này. |
| 14 | Chạy A/B và C/D trên test sau khi đã khóa cấu hình. Kết quả JSON dưới working. |
| 15 | Xuất adapter, tokenizer, nhật ký và checksum. Tải thư mục `adapter/` từ Notebook Output. |
| 16 | Tùy chọn merge CPU nếu đủ RAM/đĩa. Có thể xuất GGUF trên máy khác theo hướng dẫn bên dưới. |

Không chia model giữa hai T4 bằng cấu hình hiện tại. DDP cần thử riêng với mỗi process có thiết bị riêng, kiểm đồng nhất batch/gradient, ghi một bộ checkpoint từ rank 0 và xác nhận resume trước khi bật. Smoke một GPU qua rồi mới cân nhắc thử DDP. Khi dùng trainer hiện tại, bật FP16 trên Tesla T4 và giữ kích thước microbatch 1.

V1 là bộ pilot để kiểm chứng pipeline. Notebook xuất số đo và checkpoint từ các lần chạy thật. Colab miễn phí cấp GPU theo quota và tình trạng máy. [Colab FAQ](https://research.google.com/colaboratory/faq.html)

## Phương án Colab nếu có GPU trở lại

Mở `Archaeologist_Training_Colab.ipynb` bằng Colab. Tải `colab_training_bundle.zip` lên `MyDrive/Archaeologist/` và chọn GPU trong Runtime. Giữ Drive ở chế độ riêng tư.

| Cell | Thao tác và kết quả |
|---:|---|
| 1 | Kiểm CUDA bằng tensor GPU và in tên thiết bị, CUDA, Torch. |
| 2 | Mount Drive và xác định thư mục chạy, mặc định `MyDrive/Archaeologist/pilot_click_v1`. |
| 3 | Giải nén ZIP đã chuẩn bị và cài các bản PEFT, Transformers, bitsandbytes, Accelerate, datasets đã pin. Dùng Torch CUDA có sẵn trên Colab. |
| 4 | Đọc splits, đối chiếu checksum và lấy Qwen2.5-Coder-7B-Instruct revision cố định. |
| 5 | Dry-run trên CPU. Kiểm JSONL, ID và giao nhau của repository, nhóm nguồn, đường dẫn và evidence. |
| 6 | Đo token bằng chat template của Qwen. Tự chọn ít nhất 1.024 token, tối đa 2.048 cho pilot, và dừng khi thiếu ngân sách thay vì cắt evidence hoặc câu trả lời. |
| 7 | Nạp base NF4 và chạy một câu validation để xác minh GPU và định dạng inference. |
| 8 | Đo baseline A/B trên validation cùng một base revision. |
| 9 | Tạo tham số QLoRA r=16, alpha=32, learning rate 1e-4, microbatch 1, tích lũy 8, 1 epoch, seed 42 và gradient checkpointing. T4 dùng FP16. |
| 10 | Chạy một optimizer step vào thư mục smoke riêng. Xác nhận adapter có thật. |
| 11 | Huấn luyện chính, ghi checkpoint mỗi 2 optimizer steps và ghi nhật ký dưới Drive. |
| 12 | Liệt kê checkpoint Drive và xác nhận có trainer state. |
| 13 | Nếu gián đoạn, chạy lại cell 1–9 để khôi phục cấu hình, sau đó resume từ checkpoint có optimizer/trainer state. Nếu chưa có checkpoint, chạy lại cell 11. |
| 14 | Chạy A/B và C/D trên test, ghi dự đoán theo ID và metrics. Test dùng để đối chiếu sau khi khóa cấu hình. |
| 15 | Xuất adapter, tokenizer, run config, log và SHA-256. |
| 16 | Nếu đủ RAM/đĩa, merge trên CPU. Nếu thiếu tài nguyên, mang adapter và manifest sang máy CPU khác. |

## Từ adapter tới Ollama và FastAPI

Chạy trên máy CPU có đủ RAM/đĩa để nạp base FP16, không dùng GPU RTX 3050 để fine-tune. Pin một revision llama.cpp và lưu revision vào nhật ký chuyển đổi:

```sh
python research/merge_adapter.py --adapter /path/to/adapter --out /path/to/merged-fp16
python /path/to/llama.cpp/convert_hf_to_gguf.py /path/to/merged-fp16 --outfile /path/to/archaeologist-f16.gguf --outtype f16
/path/to/llama-quantize /path/to/archaeologist-f16.gguf /path/to/archaeologist-q4_k_m.gguf Q4_K_M
ollama create archaeologist-ai:v1 -f Modelfile
```

Đặt `Modelfile.example` và GGUF cùng thư mục rồi đổi tên thành `Modelfile`. Dùng Qwen chat template đúng, kiểm tra trả lời và EOS trước/sau quantization. Với 4 GB VRAM, cần đo CPU/GPU offload, RAM và thời gian ở context 1.024–2.048. Cấu hình một provider `openai_compatible`, `LLM_MODEL=archaeologist-ai:v1` và URL Ollama có hậu tố `/v1` từ vị trí backend. Nếu FastAPI chạy trong Docker Desktop, URL thường là `http://host.docker.internal:11434/v1` nếu Ollama chấp nhận kết nối từ container. Backend hiện cần trường key có giá trị; provider Ollama local có thể dùng giá trị giữ chỗ khi endpoint hỗ trợ. [Ollama Import](https://docs.ollama.com/import)

## Đọc kết quả

- A là base không retrieval. B là base + lexical RAG. C là adapter + cùng lexical RAG. D là adapter + rank hybrid trên chỉ mục các excerpt, symbol/AST, cạnh import cục bộ và kiểm tra identifier/citation. Đây là benchmark offline trên corpus trích đoạn, khác với ingest cả dự án và chạy FastAPI đầu cuối.
- Runner đo recall@k của range, tỷ lệ citation trùng range chuẩn, identifier-support proxy ở D, khớp chính xác quan hệ FK của ERD, thời gian từng câu và bộ nhớ CUDA được Torch ghi nhận. Citation đúng range không đủ để chứng minh mệnh đề. Intent/feature F1, độ chính xác cấp cột ERD, bug localization, patch test-pass, unsupported claim và đa lượt cần thêm bộ nhãn đánh giá riêng. JSON kết quả ghi các metric chưa có ground truth thay vì điền điểm.
- Báo cáo riêng tổng số case, điểm theo tác vụ, dự đoán sai, lỗi và câu từ chối. So sánh sau khi khóa câu hỏi, context và revision. Số lượng mẫu pilot chưa phù hợp để kết luận triển khai diện rộng.
