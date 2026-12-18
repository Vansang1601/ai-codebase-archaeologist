"""Validate and prepare a real Kaggle adapter without loading weights during import."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import ZipFile

BASE = "Qwen/Qwen2.5-Coder-7B-Instruct"
REVISION = "c03e6d358207e414f1eca0bb1891e29f1db0e242"
DEFAULT = Path(__file__).resolve().parent / "model_artifacts/kaggle-v2/adapter"
REQUIRED = {"SHA256.json", "run-config.json", "adapter_config.json", "adapter_model.safetensors",
            "tokenizer.json", "tokenizer_config.json"}
OPTIONAL = {"chat_template.jinja", "special_tokens_map.json", "added_tokens.json",
            "README.md", "training_log.json"}


def digest(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def load_json(path: Path) -> dict:
    if path.stat().st_size > 64 * 1024**2:
        raise ValueError(f"Oversized JSON: {path.name}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object: {path.name}")
    return data


def check_safetensors(path: Path) -> None:
    with path.open("rb") as stream:
        head = stream.read(8)
        if len(head) != 8:
            raise ValueError("Incomplete safetensors")
        size = struct.unpack("<Q", head)[0]
        if not 2 <= size <= 16 * 1024**2 or path.stat().st_size <= 8 + size:
            raise ValueError("Invalid safetensors header range")
        tensors = json.loads(stream.read(size))
    if not isinstance(tensors, dict):
        raise ValueError("Invalid tensor table")
    tensor_bytes = path.stat().st_size - size - 8
    widths = {"F16": 2, "BF16": 2, "F32": 4, "F64": 8}
    spans, parts = [], {}
    for name, tensor in tensors.items():
        if name == "__metadata__":
            continue
        match = re.fullmatch(r"(.+)\.lora_([AB])\.weight", name)
        if not match or not isinstance(tensor, dict):
            raise ValueError("Unexpected non-LoRA tensor")
        shape, offsets = tensor.get("shape"), tensor.get("data_offsets")
        if (not isinstance(shape, list) or len(shape) != 2 or not all(type(n) is int and n > 0 for n in shape)
                or not isinstance(offsets, list) or len(offsets) != 2 or not all(type(n) is int for n in offsets)):
            raise ValueError("Invalid LoRA shape/offsets")
        start, end = offsets
        if not 0 <= start < end <= tensor_bytes or end - start != shape[0] * shape[1] * widths.get(tensor.get("dtype"), 0):
            raise ValueError("Invalid LoRA tensor range")
        spans.append((start, end))
        parts.setdefault(match[1], {})[match[2]] = shape
    boundary = 0
    for start, end in sorted(spans):
        if start != boundary:
            raise ValueError("Overlapping or missing tensor bytes")
        boundary = end
    if not parts or boundary != tensor_bytes or any(set(p) != {"A", "B"} or p["A"][0] != p["B"][1] for p in parts.values()):
        raise ValueError("Missing or incompatible LoRA tensor pairs")


def inspect_adapter(folder: Path) -> dict:
    manifest = load_json(folder / "SHA256.json")
    if not REQUIRED - {"SHA256.json"} <= manifest.keys() or not manifest.keys() <= (REQUIRED | OPTIONAL) - {"SHA256.json"}:
        raise ValueError("Unexpected or incomplete adapter manifest")
    for name, expected in manifest.items():
        file = folder / name
        if file.is_symlink() or not file.is_file() or not isinstance(expected, str) or digest(file) != expected.lower():
            raise ValueError(f"Missing file or checksum mismatch: {name}")
    run = load_json(folder / "run-config.json")
    adapter = load_json(folder / "adapter_config.json")
    tokenizer = load_json(folder / "tokenizer_config.json")
    if run.get("model") != BASE or run.get("revision") != REVISION or adapter.get("base_model_name_or_path") != BASE:
        raise ValueError("Adapter does not match the pinned Qwen base revision")
    if adapter.get("revision") not in (None, REVISION):
        raise ValueError("Adapter config revision disagrees with the run")
    if (adapter.get("peft_type"), adapter.get("task_type")) != ("LORA", "CAUSAL_LM"):
        raise ValueError("Expected a causal LM LoRA adapter")
    if tokenizer.get("auto_map") or tokenizer.get("eos_token") not in ("<|im_end|>", {"content": "<|im_end|>"}):
        raise ValueError("Unsupported tokenizer configuration")
    if not tokenizer.get("chat_template") and "chat_template.jinja" not in manifest:
        raise ValueError("Missing assistant chat template")
    if not load_json(folder / "tokenizer.json").get("model"):
        raise ValueError("Missing fast tokenizer model")
    check_safetensors(folder / "adapter_model.safetensors")
    return {"model": BASE, "revision": REVISION, "rank": adapter.get("r"), "files_verified": len(manifest)}


def import_adapter(source: Path, destination: Path) -> dict:
    if destination.exists():
        raise FileExistsError("Choose a new destination; the current adapter is preserved")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".adapter-") as temporary:
        stage = Path(temporary) / "verified"
        stage.mkdir()
        filenames = REQUIRED | OPTIONAL
        if source.is_dir():
            for name in filenames:
                path = source / name
                if path.is_file() and not path.is_symlink():
                    maximum = 2 * 1024**3 if name.endswith(".safetensors") else 64 * 1024**2
                    if path.stat().st_size > maximum:
                        raise ValueError(f"Oversized artifact: {name}")
                    shutil.copyfile(path, stage / name)
        else:
            with ZipFile(source) as archive:
                members = archive.infolist()
                manifests = [item.filename.rsplit("/", 1)[0] + "/" if "/" in item.filename else ""
                             for item in members if item.filename.rsplit("/", 1)[-1] == "SHA256.json"]
                if len(manifests) != 1 or len(members) > 5000:
                    raise ValueError("Select an archive with exactly one adapter manifest")
                seen = set()
                for item in members:
                    if not item.filename.startswith(manifests[0]):
                        continue
                    name = item.filename[len(manifests[0]):]
                    if name not in filenames:
                        continue
                    maximum = 2 * 1024**3 if name.endswith(".safetensors") else 64 * 1024**2
                    if name in seen or item.file_size > maximum:
                        raise ValueError(f"Duplicate or oversized artifact: {name}")
                    seen.add(name)
                    with archive.open(item) as member, (stage / name).open("xb") as file:
                        shutil.copyfileobj(member, file)
        report = inspect_adapter(stage)
        manifest = load_json(stage / "SHA256.json")
        for file in stage.iterdir():
            if file.name != "SHA256.json" and file.name not in manifest:
                file.unlink()
        stage.rename(destination)
    return report


def convert_lora(adapter: Path, config: Path, llama: Path, output: Path) -> dict:
    inspect_adapter(adapter)
    expected = "c0242402ad6a13b331ea320feea8c7e3776ffb7a4eff0757b9cd667e116d9a28"
    if digest(config) != expected:
        raise ValueError("Base config checksum does not match the pinned Qwen revision")
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        stage = Path(directory)
        shutil.copyfile(config, stage / "config.json")
        converted = stage / "adapter.gguf"
        subprocess.run([sys.executable, str(llama / "convert_lora_to_gguf.py"), "--base", str(stage),
                        "--outfile", str(converted), "--outtype", "f16", str(adapter)], check=True)
        with converted.open("rb") as artifact:
            if artifact.read(4) != b"GGUF":
                raise ValueError("Converter did not produce a GGUF adapter")
        converted.rename(output)
    return {"adapter_gguf": str(output), "sha256": digest(output), "bytes": output.stat().st_size}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def health(url: str, model: str, fastapi: str | None, generate: bool = False) -> dict:
    opener = build_opener(NoRedirect())
    for endpoint in (url, fastapi):
        if endpoint:
            parsed = urlsplit(endpoint)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.query or parsed.fragment:
                raise ValueError("Use a plain HTTP(S) service URL without credentials or query")
    key = os.getenv("LLM_API_KEY", "")
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    with opener.open(Request(url.rstrip("/") + "/models", headers=headers), timeout=10) as response:
        records = json.load(response)["data"]
    available = any(isinstance(row, dict) and row.get("id") == model for row in records)
    result = {"model": model, "listed": available}
    if generate:
        result["generation_ok"] = False
        if available:
            body = json.dumps({"model": model, "messages": [{"role": "user", "content": "Reply with OK."}],
                               "stream": False, "max_tokens": 12}).encode()
            with opener.open(Request(url.rstrip("/") + "/chat/completions", data=body,
                                     headers={**headers, "Content-Type": "application/json"}), timeout=90) as response:
                message = json.load(response)["choices"][0]["message"]["content"]
            result["generation_ok"] = isinstance(message, str) and bool(message.strip())
    if fastapi:
        with opener.open(fastapi.rstrip("/") + "/api/llm/health", timeout=10) as response:
            status = json.load(response)
        result["fastapi_available"] = status.get("available") is True and status.get("model") == model
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    incoming = commands.add_parser("import")
    incoming.add_argument("source", type=Path)
    incoming.add_argument("--out", type=Path, default=DEFAULT)
    check = commands.add_parser("inspect")
    check.add_argument("--adapter", type=Path, default=DEFAULT)
    merge = commands.add_parser("merge")
    merge.add_argument("--adapter", type=Path, default=DEFAULT)
    merge.add_argument("--out", type=Path, required=True)
    gguf = commands.add_parser("gguf")
    gguf.add_argument("--merged", type=Path, required=True)
    gguf.add_argument("--llama", type=Path, required=True)
    gguf.add_argument("--quantizer", type=Path, required=True)
    gguf.add_argument("--out", type=Path, required=True)
    lora = commands.add_parser("adapter-gguf")
    lora.add_argument("--adapter", type=Path, default=DEFAULT)
    lora.add_argument("--config", type=Path, required=True)
    lora.add_argument("--llama", type=Path, required=True)
    lora.add_argument("--out", type=Path, required=True)
    final = commands.add_parser("prepare-final")
    final.add_argument("source", type=Path)
    final.add_argument("--config", type=Path, required=True)
    final.add_argument("--llama", type=Path, required=True)
    final.add_argument("--out", type=Path, required=True)
    probe = commands.add_parser("health")
    probe.add_argument("--url", required=True)
    probe.add_argument("--model", required=True)
    probe.add_argument("--fastapi")
    probe.add_argument("--generate", action="store_true")
    args = parser.parse_args()
    if args.command == "import":
        print(json.dumps(import_adapter(args.source, args.out), indent=2))
    elif args.command == "inspect":
        print(json.dumps(inspect_adapter(args.adapter), indent=2))
    elif args.command == "merge":
        inspect_adapter(args.adapter)
        if args.out.exists():
            raise FileExistsError("Choose a new merged output directory")
        subprocess.run([sys.executable, str(Path(__file__).with_name("merge_adapter.py")), "--adapter",
                        str(args.adapter), "--out", str(args.out)], check=True)
    elif args.command == "prepare-final":
        args.out.mkdir(parents=True, exist_ok=False)
        adapter = args.out / "adapter"
        import_adapter(args.source, adapter)
        print(json.dumps(convert_lora(adapter, args.config, args.llama, args.out / "adapter-final.gguf"), indent=2))
    elif args.command == "adapter-gguf":
        print(json.dumps(convert_lora(args.adapter, args.config, args.llama, args.out), indent=2))
    elif args.command == "gguf":
        interim = args.out.with_suffix(".f16.gguf")
        if args.out.exists() or interim.exists() or not (args.merged / "config.json").is_file():
            raise ValueError("Expected a merged model directory and unused output paths")
        subprocess.run([sys.executable, str(args.llama / "convert_hf_to_gguf.py"), str(args.merged),
                        "--outfile", str(interim), "--outtype", "f16"], check=True)
        subprocess.run([str(args.quantizer.resolve()), str(interim), str(args.out), "Q4_K_M"], check=True)
        with args.out.open("rb") as artifact:
            if artifact.read(4) != b"GGUF":
                raise ValueError("Quantizer did not produce a GGUF artifact")
        print(json.dumps({"gguf": str(args.out), "sha256": digest(args.out)}))
    else:
        result = health(args.url, args.model, args.fastapi, args.generate)
        print(json.dumps(result, indent=2))
        if not result["listed"] or result.get("fastapi_available") is False or result.get("generation_ok") is False:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
