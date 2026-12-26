"""Offline import of the pinned Archie Upgrade. No Torch, merge or network."""
import argparse
import hashlib
import json
import math
import struct
from pathlib import Path
from zipfile import ZipFile
from integrate_model import BASE, REVISION, check_safetensors, digest, load_json

ROOT = Path(__file__).resolve().parent
MODELS = ROOT / "model_artifacts"
V2 = MODELS / "kaggle-v2"
DEST = MODELS / "kaggle-upgrade"
PARENT_HASH = "8c30ecac08658fb767cbe72942ed61fd03a00a55099534e95b94e473b667cfb5"
ZIP_HASH = "3b0d6988152dff73bbea5829c5df7130d42303940297a97b6452f7f961341ee1"
NAMES = {"training_log.json", "adapter_model.safetensors", "adapter_config.json",
         "tokenizer_config.json", "tokenizer.json", "chat_template.jinja", "README.md"}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def import_upgrade(path, bundle):
    require(digest(path) == ZIP_HASH, "Unexpected Upgrade archive")
    folder = DEST / "adapter"
    with ZipFile(path) as z:
        require(len(z.namelist()) == 8 and z.testzip() is None, "Archive CRC")
        manifest = json.loads(z.read("adapter/SHA256.json"))
        require(set(manifest) == NAMES, "Unexpected manifest")
        for name, checksum in manifest.items():
            with z.open("adapter/" + name) as f:
                require(hashlib.file_digest(f, "sha256").hexdigest() == checksum, name)
        log = json.loads(z.read("adapter/training_log.json"))
        conf = json.loads(z.read("adapter/adapter_config.json"))
        require(log["model"] == BASE == conf["base_model_name_or_path"] and
                log["revision"] == REVISION and conf["revision"] in (None, REVISION), "Revision")
        require(conf["peft_type"] == "LORA" and conf["task_type"] == "CAUSAL_LM"
                and conf["lora_alpha"] == 32 and conf["r"] == 16 and not conf["use_dora"]
                and not conf["use_rslora"] and not conf["fan_in_fan_out"], "LoRA configuration")
        require(len(log["step_losses"]) == 16 and log["epochs"] == 1 and
                all(math.isfinite(n) for n in log["step_losses"]) and
                log["train_count"] == 61 and log["test_count"] == 16, "Training log")
        require(sha(bundle.read("upgrade_sha256.json")) == log["manifest"], "Dataset identity")
        hashes = json.loads(bundle.read("upgrade_sha256.json"))
        for k, n in (("train",61), ("validation",11), ("test",16)):
            data = bundle.read(k+".jsonl")
            require(sha(data) == hashes[k+".jsonl"] and len(data.splitlines()) == n, k)
        require(log["parent_sha256"] == hashes["parent/adapter_model.safetensors"], "Parent")
        with ZipFile(path.with_name("archaeologist_final_adapter.zip")) as old:
            for name in ("tokenizer.json","tokenizer_config.json","chat_template.jinja"):
                require(sha(old.read("adapter/"+name)) == manifest[name], name)
            with old.open("adapter/adapter_model.safetensors") as f:
                require(hashlib.file_digest(f,"sha256").hexdigest() == log["parent_sha256"], "Final-633")
        folder.mkdir(parents=True, exist_ok=True)
        for name in sorted(NAMES | {"SHA256.json"}):
            target = folder / name
            if not target.exists():
                with z.open("adapter/"+name) as src, target.open("xb") as dst:
                    while chunk := src.read(1024**2):
                        dst.write(chunk)
            require(digest(target) == (manifest.get(name) or sha(z.read("adapter/SHA256.json"))), name)
    check_safetensors(folder/"adapter_model.safetensors")
    print("CRC, 7 hashes, tokenizer, dataset 61/11/16, parent, revision and PEFT OK", flush=True)
    return folder


def layout():
    # Only use the known-good Qwen2 header and tensor directory, never V2 weights.
    with (V2/"adapter-v2.gguf").open("rb") as f:
        require(struct.unpack("<4sIQQ",f.read(24)) == (b"GGUF",3,392,11), "GGUF layout")
        f.seek(645)
        fields = {}
        for i in range(392):
            size, = struct.unpack("<Q",f.read(8))
            require(0 < size < 128, "Tensor name")
            name=f.read(size).decode()
            nd,x,y,kind,offset=struct.unpack("<IQQIQ",f.read(32))
            require(nd == 2 and kind == 1 and name not in fields, name)
            fields[name]=([y,x],offset)
        end=(f.tell()+31)//32*32
        f.seek(0)
        return f.read(end), fields


def convert(src, header, fields, dst=None):
    length, = struct.unpack("<Q",src.read(8))
    require(0 < length < 2**20, "Safetensors index")
    table=json.loads(src.read(length))
    table.pop("__metadata__",None)
    require(len(table)==len(fields)==392,"Tensor count")
    h=hashlib.sha256()
    def emit(data):
        h.update(data)
        if dst:
            dst.write(data)
    emit(header)
    position=0
    for key, item in sorted(table.items(), key=lambda p:p[1]["data_offsets"][0]):
        layer,block,proj,part=key.split(".")[4:8]
        require(block in ("mlp","self_attn") and part in ("lora_A","lora_B"), key)
        name="blk."+layer+"."+("ffn_" if block=="mlp" else "attn_")+proj.removesuffix("_proj")+".weight."+part.lower()
        name=name.replace(".attn_o.",".attn_output.")
        shape,offset=fields[name]
        start,stop=item["data_offsets"]
        require(shape==item["shape"] and offset*2==start==position and item["dtype"]=="F32", key)
        count=math.prod(shape)
        require(stop-start==4*count,key)
        values=struct.unpack(f"<{count}f",src.read(stop-start))
        require(all(map(math.isfinite,values)),key)
        emit(struct.pack(f"<{count}e",*values))
        position=stop
    require(not src.read(1), "Trailing data")
    return h.hexdigest()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("archive",type=Path)
    args=parser.parse_args()
    with ZipFile(ROOT/"Upgrade_Kaggle/Archie_Upgrade.zip") as bundle:
        folder=import_upgrade(args.archive,bundle)
        header,fields=layout()
        with bundle.open("parent/adapter_model.safetensors") as src:
            previous=convert(src,header,fields)
        print("Reference conversion:",previous,flush=True)
        require(previous == PARENT_HASH,"Conversion differs from known Final-633")
    target=DEST/"adapter-upgrade.gguf"
    with (folder/"adapter_model.safetensors").open("rb") as src:
        if target.exists():
            expected=convert(src,header,fields)
        else:
            with target.open("xb") as dst:
                expected=convert(src,header,fields,dst)
    require(expected!=previous and digest(target)==expected,"Upgrade output")
    print(target,expected,target.stat().st_size)


if __name__=="__main__":
    main()
