# Nghiên cứu LLM — hai nguồn đầu vào, hai repository, một mô hình

## 1. Đặc tả dữ liệu

| Trường | Kiểu | Ý nghĩa |
|---|---|---|
| repository | URL | Kho mã được cấp quyền |
| project_name | string | Tên nghiên cứu |
| commit_sha | 40/64 hex | Snapshot cố định |
| input.source_code | object | path, line_start, line_end, content |
| input.description | object | README/docs có range và nội dung |
| instruction | string | Câu hỏi/yêu cầu phân tích |
| answer | string | Đáp án chuẩn do nhóm kiểm duyệt, dẫn [E1], [E2] nếu phù hợp |
| evidence | array | [source_code, description] |
| license, reviewed | string, boolean | Giấy phép và xác nhận người kiểm duyệt |

Mẫu code và mô tả phải cùng SHA. README chỉ là ngữ cảnh; không suy diễn rằng tài liệu xác nhận từng symbol. Không sử dụng dữ liệu chưa được phép hoặc chứa secret. Filter chỉ là phòng vệ cơ bản, người kiểm duyệt bắt buộc rà lại.

## 2. Chuẩn bị dữ liệu (chạy từ root dự án)

Có hai đường: (A) website `/research` chọn hai snapshot đã phân tích, duyệt và xuất `reviewed-two-repositories.jsonl`; (B) CLI dùng `research/repositories.json` chọn Flask tag 3.1.0 và Click tag 8.1.8 (đề xuất, xác nhận tag/giấy phép khi clone thực tế). CLI clone đúng hai kho, ghi manifest SHA, trích AST Python và ghép đoạn mô tả. Không thực thi code clone.

```powershell
py -3 research/two_repos.py collect --work research/work --out research/data/candidates.jsonl --limit 100
```

Mở `candidates.jsonl` trong IDE. Với mỗi dòng, đọc code và tài liệu, sửa instruction nếu cần, điền `answer` có citation [E1] (source), [E2] (description, nếu hỗ trợ), kiểm tra license và đặt `reviewed: true`. Lưu riêng `research/data/reviewed.jsonl` chỉ chứa dòng đã duyệt. Không sửa evidence; nếu muốn đoạn khác, chọn mẫu khác. Nếu dùng web, lưu file tải xuống đúng tên. CLI kiểm tra toàn bộ file khi dùng `--work`:

```powershell
py -3 research/two_repos.py split --input research/data/reviewed.jsonl --out research/splits --work research/work
```

Nếu dataset được xuất từ web và không có clone đúng SHA, bỏ `--work` (validation chỉ kiểm tra cấu trúc; nhóm phải đối chiếu nguồn qua website/Git). Mỗi repository cần ít nhất 3 tệp mã nguồn khác nhau đã duyệt. Train/validation/test tách theo repository+file, loại đoạn code trùng chính xác. Hai repository đều xuất hiện ở cả ba tập; README có thể trùng. Điều này **không chứng minh tổng quát hóa sang repo mới**. Để đo khả năng tổng quát hóa, giữ thêm kho thứ ba hoàn toàn độc lập hoặc leave-one-repo-out trong thí nghiệm riêng. `prepare_dataset.py` là splitter chặt theo repo cho tập >=3 kho, không dùng thay splitter hai kho. Bản bàn giao không chứa nhãn tự tạo giả hoặc dataset đã train.

## 3. Train trên Colab GPU / Lab

Nén thư mục `research`, `backend/app/research_data.py` (giữ đường dẫn repo), và `research/splits` để upload vào môi trường GPU có cấu trúc root tương tự. Không upload .env/secret. Cài PyTorch CUDA phù hợp, sau đó từ root:

```bash
python -m pip install -r research/requirements.txt
python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'NO GPU')"
python -c "from huggingface_hub import model_info; print(model_info('Qwen/Qwen3-4B').sha)"
```

Ghi lại SHA được in, chạy một lần với context 1024 và epoch 1. Thay `MODEL_SHA` bằng SHA thật, không giữ placeholder.

```bash
python research/train_lora.py --model Qwen/Qwen3-4B --revision MODEL_SHA --data research/splits --out research/checkpoints/archaeologist-lora --max-length 1024 --epochs 1
```

Script QLoRA NF4 + double quantization, rank 16 alpha 32, batch 1 accumulation 8, LR 1e-4; assistant-only loss; bỏ mẫu dài (in số lượng); train và eval validation, không dùng test vào train. Log config và adapter. Script cần kiểm tra CUDA, phiên bản Transformers/PEFT/bitsandbytes và thực nghiệm thật. Đo VRAM trước khi tăng context/epoch. Có thể dùng Colab terminal hoặc một notebook cell `!python ...`; phiên GPU và dependency chưa chạy ở môi trường bàn giao.

## 4. Merge, xuất và chạy Ollama

```bash
python research/merge_adapter.py --adapter research/checkpoints/archaeologist-lora --out research/outputs/merged
```

Cần RAM/SSD đủ cho trọng số FP16; nếu không đủ dùng máy Lab. Với llama.cpp bản hỗ trợ Qwen3, dùng script `convert_hf_to_gguf.py` từ repo llama.cpp và `llama-quantize` đã build:

```bash
python /path/to/llama.cpp/convert_hf_to_gguf.py research/outputs/merged --outfile research/outputs/archaeologist-f16.gguf --outtype f16
/path/to/llama.cpp/build/bin/llama-quantize research/outputs/archaeologist-f16.gguf research/outputs/archaeologist-q4_k_m.gguf Q4_K_M
```

Lấy file GGUF và `Modelfile.example` về cùng thư mục, đổi tên Modelfile.example thành Modelfile, kiểm tra tên file và template Qwen3 non-thinking tương thích trước khi import:

```powershell
ollama create archaeologist-ai:v1 -f Modelfile
ollama run archaeologist-ai:v1
```

## 5. Đánh giá trước và sau train (máy chạy Ollama)

```powershell
py -3 research/evaluate_model.py --test research/splits/test.jsonl --models qwen3:4b archaeologist-ai:v1 --out research/outputs/comparison.json
```

Lưu prediction, reference, citation ID validity, recall ID, lỗi và độ trễ. Cần chấm tay groundedness, factuality và tiêu chí M1–M7 (>=40 Q&A, >=10 impact, >=3 cấu hình retrieval, >=3 lần đo hiệu năng). Không coi structural citation là correctness. `evaluate_retrieval.py` có harness đối chứng keyword/vector/hybrid trên labeled cases. Chỉ đổi model trên web nếu kết quả phù hợp; sửa `.env` LLM_MODEL rồi `docker compose up -d --force-recreate backend`. Không thay đổi BGE/RAG trong đối chứng trước-sau QLoRA. Không tự nhận đã train trước khi có trọng số và log thực nghiệm.
