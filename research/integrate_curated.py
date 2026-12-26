"""Verify and install Kaggle Curated artifacts offline, without enabling inference."""
from __future__ import annotations
import hashlib, math, json, re, struct, sys, tempfile
from pathlib import Path
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parent
DEST=ROOT/"model_artifacts/kaggle-curated"
BASE="Qwen/Qwen2.5-Coder-7B-Instruct"
REVISION="c03e6d358207e414f1eca0bb1891e29f1db0e242"
UPGRADE=ROOT/"model_artifacts/kaggle-upgrade/adapter"
GGUF_NAME="adapter-archie-curated.gguf"
ZIP_NAME="Archie_Curated_adapter.zip"

def sha(data): return hashlib.sha256(data).hexdigest()
def file_sha(path):
    with path.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def need(ok,msg):
    if not ok: raise ValueError(msg)
def load_json(data,name):
    value=json.loads(data)
    need(isinstance(value,dict),f"{name} must be a JSON object")
    return value

def validate_training(log):
    # This notebook pins the split via its archive digest. It does not emit validation_count.
    need(log.get("manifest") == "bd972b126f31034d6de5a8206d8231cecf321f6ae54e45bd0bcea252925366b1",
         "Dataset does not match the verified Curated split")
    need(log.get("epochs") == 1 and log.get("accumulation") == 16, "Unexpected training settings")
    losses = log.get("step_losses")
    need(isinstance(losses, list) and len(losses) == math.ceil(18975 / 16), "Incomplete epoch")
    def valid(value):
        return type(value) in (float, int) and math.isfinite(value) and value >= 0
    need(all(map(valid, losses)), "Invalid training loss")
    for group in ("validation_groups_before", "validation_groups_after", "test_groups"):
        metrics = log.get(group)
        need(isinstance(metrics, dict) and {"original", "simulated"} <= metrics.keys()
             and all(map(valid, metrics.values())), "Invalid or missing " + group)
    need(re.fullmatch("[0-9a-f]{64}", log.get("gguf_sha256") or ""), "Missing final GGUF digest")


def inspect_adapter(archive):
    with ZipFile(archive) as z:
        entries = z.infolist()
        need(len(entries) <= 16 and sum(item.file_size for item in entries) <= 350 * 1024**2,
             "Unexpected archive size")
        need(len(set(z.namelist())) == len(entries), "Duplicate archive entries")
        need(z.testzip() is None,"ZIP CRC failure")
        names=z.namelist()
        manifests=[n for n in names if n.rsplit("/",1)[-1]=="SHA256.json"]
        need(len(manifests)==1,"Expected one adapter SHA256.json")
        prefix=manifests[0].rsplit("/",1)[0]+"/"
        manifest=load_json(z.read(manifests[0]),"SHA256.json")
        need(all("/" not in n and "\\" not in n and n not in (".","..") for n in manifest),
             "Unsafe manifest path")
        required={"chat_template.jinja","adapter_config.json","adapter_model.safetensors","tokenizer.json","tokenizer_config.json","training_log.json"}
        need(required.issubset(manifest),"Adapter checksum manifest is incomplete")
        need(set(manifest)<=required|{"chat_template.jinja","README.md","run-config.json"},"Unexpected adapter files")
        for name,checksum in manifest.items():
            need(re.fullmatch(r"[0-9a-fA-F]{64}",checksum or "") is not None,f"Invalid SHA for {name}")
            need(file_sha_stream(z,prefix+name)==checksum.lower(),f"SHA mismatch: {name}")
        config=load_json(z.read(prefix+"adapter_config.json"),"adapter_config.json")
        log=load_json(z.read(prefix+"training_log.json"),"training_log.json")
        validate_training(log)
        tok=load_json(z.read(prefix+"tokenizer_config.json"),"tokenizer_config.json")
        need(config.get("base_model_name_or_path")==BASE and log.get("model")==BASE,"Wrong base model")
        need(log.get("revision")==REVISION and config.get("revision") in (None,"",REVISION),"Wrong base revision")
        need(config.get("peft_type")=="LORA" and config.get("task_type")=="CAUSAL_LM","Expected causal LoRA")
        need(config.get("r")==16 and config.get("lora_alpha")==32 and not config.get("use_dora") and not config.get("use_rslora"),"Unsupported LoRA config")
        need(log.get("train_count")==18975 and log.get("test_count")==287 and log.get("validation_count",211)==211,"Counts do not match Curated run")
        need(log.get("parent_sha256")==file_sha(UPGRADE/"adapter_model.safetensors"),"Curated adapter does not inherit the installed Upgrade adapter")
        need(tok.get("auto_map") is None,"Remote tokenizer code is not allowed")
        token_data=load_json(z.read(prefix+"tokenizer.json"),"tokenizer.json")
        need(token_data.get("model"),"Tokenizer model missing")
        for name in ("tokenizer.json","tokenizer_config.json","chat_template.jinja"):
            if name in manifest:
                expected=file_sha(UPGRADE/name) if name!="chat_template.jinja" or (UPGRADE/name).exists() else None
                if expected: need(manifest[name]==expected,f"Tokenizer/template differs from Upgrade: {name}")
        raw=z.read(prefix+"adapter_model.safetensors")
        from integrate_model import check_safetensors
        # Validate tensor spans, data types and paired A/B shapes.
        with tempfile.NamedTemporaryFile(prefix="curated-check-",suffix=".safetensors",delete=False) as tmp:
            temp=Path(tmp.name)
            tmp.write(raw)
        try:
            check_safetensors(temp)
        finally:
            temp.unlink(missing_ok=True)
        size=struct.unpack("<Q",raw[:8])[0]
        need(0<size<16*1024**2 and len(raw)>size+8,"Invalid safetensors header")
        tensors=json.loads(raw[8:8+size])
        tensors.pop("__metadata__",None)
        need(len(tensors)==392,"Expected 392 adapter tensors")
        spans=[]
        for name,item in tensors.items():
            need(re.fullmatch(r".+\.lora_[AB]\.weight",name),"Non-LoRA tensor found")
            shape=item.get("shape",[])
            offsets=item.get("data_offsets",[])
            need(len(shape)==2 and all(type(x) is int and x>0 for x in shape),"Invalid tensor shape")
            need(len(offsets)==2 and type(offsets[0]) is int and type(offsets[1]) is int,"Invalid tensor offsets")
            spans.append(tuple(offsets))
        need(all(a[1]<=b[0] for a,b in zip(sorted(spans),sorted(spans)[1:])),"Overlapping tensors")
        return {"manifest":manifest,"log":log,"files":{n:z.read(prefix+n) for n in manifest}}

def file_sha_stream(z,name):
    h=hashlib.sha256()
    with z.open(name) as f:
        for block in iter(lambda:f.read(1024*1024),b""):h.update(block)
    return h.hexdigest()

def inspect_gguf(path):
    with path.open("rb") as f:
        magic,version,count,metadata=struct.unpack("<4sIQQ",f.read(24))
        need(magic==b"GGUF" and version in (2,3),"Invalid GGUF header")
        need(count==392 and metadata>=8,"Expected 392 Qwen adapter tensors")
        return {"version":version,"tensor_count":count,"metadata_fields":metadata,"bytes":path.stat().st_size}

def install(adapter_zip,gguf_path):
    need(DEST.exists() is False,"Curated destination exists. Refusing to overwrite.")
    need(file_sha(adapter_zip) == "5b9829c980770e5e5679874507e66343dea98ad2b6e20d401464fa9a748a579b",
         "Expected the final ZIP from Kaggle version 387279599")
    check=inspect_adapter(adapter_zip)
    gguf=inspect_gguf(gguf_path)
    expected = check["log"]["gguf_sha256"]
    need(file_sha(gguf_path) == expected, "GGUF does not match training log")
    DEST.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".curated-",dir=DEST.parent) as tmp:
        stage=Path(tmp)/"validated"
        folder=stage/"adapter"
        folder.mkdir(parents=True)
        with ZipFile(adapter_zip) as z:
            manifest_path=next(n for n in z.namelist() if n.rsplit("/",1)[-1]=="SHA256.json")
            for name,data in check["files"].items():
                (folder/name).write_bytes(data)
            (folder/"SHA256.json").write_bytes(z.read(manifest_path))
        target=stage/GGUF_NAME
        target.write_bytes(gguf_path.read_bytes())
        need(file_sha(target) == expected, "GGUF changed during import")
        record={"adapter_zip_name":adapter_zip.name,"adapter_zip_sha256":file_sha(adapter_zip),
          "gguf_name":target.name,"gguf_sha256":file_sha(target),"base_model":BASE,"base_revision":REVISION,
          "parent_adapter_sha256":check["log"].get("parent_sha256",check["log"].get("parent_adapter_sha256")),
          "tensor_count":gguf["tensor_count"],"rank":16,"alpha":32,
          "train_count":18975,"validation_count":211,"test_count":287,
          "validation_loss":check["log"]["validation_groups_after"]["original"],
          "simulated_validation_loss":check["log"]["validation_groups_after"]["simulated"],
          "validation_groups_before":check["log"]["validation_groups_before"],
          "validation_groups_after":check["log"]["validation_groups_after"],
          "test_groups":check["log"]["test_groups"],
          "approved_for_inference":False,"evaluation_status":"pending"}
        (stage/"curated-manifest.json").write_text(json.dumps(record,indent=2),encoding="utf8")
        stage.rename(DEST)
    print(json.dumps(record,indent=2))
    print("Installed for review. Inference is disabled pending evaluation.")

def main():
    incoming=Path(sys.argv[1] if len(sys.argv)>1 else "E:/Downloads")
    z=incoming/ZIP_NAME; g=incoming/GGUF_NAME
    if not z.exists() or not g.exists():
        raise SystemExit(f"Waiting for both files in {incoming}: {ZIP_NAME}, {GGUF_NAME}")
    install(z,g)
if __name__=="__main__":main()
