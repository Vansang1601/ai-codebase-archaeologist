"""Merge the trained LoRA into the original, non-quantized base on a sufficiently large GPU/CPU."""
import argparse,json
from pathlib import Path

def main():
 p=argparse.ArgumentParser();p.add_argument('--adapter',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
 from transformers import AutoModelForCausalLM,AutoTokenizer
 from peft import PeftModel
 import torch
 cfg=json.loads((a.adapter/'run-config.json').read_text());model=AutoModelForCausalLM.from_pretrained(cfg['model'],revision=cfg['revision'],torch_dtype=torch.float16,device_map='cpu',trust_remote_code=False,low_cpu_mem_usage=True)
 model=PeftModel.from_pretrained(model,str(a.adapter)).merge_and_unload(safe_merge=True);model.save_pretrained(a.out,safe_serialization=True);AutoTokenizer.from_pretrained(a.adapter,trust_remote_code=False).save_pretrained(a.out)
if __name__=='__main__':main()
