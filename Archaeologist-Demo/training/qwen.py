"""Kiểm tra bộ dữ liệu, huấn luyện thử QLoRA với checkpoint Transformers cục bộ hoặc đánh giá adapter đang chạy qua llama.cpp."""
from pathlib import Path
import json,sys,os,re,math,random,hashlib,argparse,time
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from chay import SYS,valid,checked,ask
def load(path):
    rows=[]
    for no,line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(),1):
        if not line.strip():continue
        row=json.loads(line);q,ev=valid(row)
        if not row['project'].strip() or not ev or len(ev)!=len(row['evidence']):raise ValueError((path,no,'empty project or missing evidence'))
        if any(e['code']!=r['text'] for e,r in zip(ev,row['evidence'])):raise ValueError((path,no,'redacted or truncated evidence'))
        checked(row['answer'],ev)
        if len(row['answer'])>1800:raise ValueError((path,no,'long answer'))
        rows.append(row)
    if not rows:raise ValueError('empty file')
    return rows
def validate(train,test):
    def norm(s):return re.sub(r'\s+','',s).casefold()
    shared={norm(x['project']) for x in train}&{norm(x['project']) for x in test}
    if shared:raise ValueError('project overlap')
    hashes=set()
    for x in train+test:
        key=norm(x['question']+'|'+''.join(e['text'] for e in x['evidence']))
        if key in hashes:raise ValueError('duplicate data')
        hashes.add(key)
    leakage={norm(e['text']) for r in train for e in r['evidence']}&{norm(e['text']) for r in test for e in r['evidence']}
    if leakage:raise ValueError('identical sources between projects')
def score(rows,port,dest):
    logs=[]
    for r in rows:
        start=time.monotonic()
        try:
            result=ask(r,port)
            target=set(re.findall(r'\[E(\d+)\]',r['answer']))
            cited=set(map(str,result['ids']))
            result.update(exact_ids=target==cited)
        except Exception as exc:result={'error':type(exc).__name__}
        logs.append({'project':r['project'],'question':r['question'],'reference':r['answer'],'elapsed':round(time.monotonic()-start,2),**result})
    with dest.open('x',encoding='utf8') as f:json.dump(logs,f,ensure_ascii=False,indent=2)
    ok=sum(x.get('exact_ids',False) for x in logs)
    print('Matching citation sets:',ok,'/',len(logs),'. Review answer meaning manually.')
    if not any(x.get('answer') for x in logs):raise SystemExit('No valid output')
def tune(a,train,test):
    if not a.base or not (a.base/'config.json').is_file():raise SystemExit('Need a local Qwen Transformers checkpoint directory, not a GGUF file.')
    if a.out.exists():raise SystemExit('Choose a NEW adapter directory.')
    if a.epochs<1 or a.steps<0:raise ValueError('epochs or steps')
    os.environ['HF_HUB_OFFLINE']='1'
    import torch
    from transformers import AutoTokenizer,AutoModelForCausalLM,BitsAndBytesConfig
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    if not torch.cuda.is_available():raise SystemExit('No CUDA device. No training started.')
    torch.manual_seed(1729);rng=random.Random(1729)
    tok=AutoTokenizer.from_pretrained(str(a.base),local_files_only=True,trust_remote_code=False)
    def encode(r):
        q,ev=valid(r)
        prompt=json.dumps({'question':q,'evidence':ev},ensure_ascii=False)
        turns=[{'role':'system','content':SYS},{'role':'user','content':prompt}]
        prefix=tok.apply_chat_template(turns,tokenize=False,add_generation_prompt=True)
        full=tok.apply_chat_template(turns+[{'role':'assistant','content':r['answer']}],tokenize=False,add_generation_prompt=False)
        ids=tok.encode(full,add_special_tokens=False);head=tok.encode(prefix,add_special_tokens=False)
        if ids[:len(head)]!=head or len(ids)<=len(head) or len(ids)>2048:raise ValueError('Check chat template and sequence length <= 2048')
        return (ids,[-100]*len(head)+ids[len(head):])
    xs=list(map(encode,train));ys=list(map(encode,test))
    dtype=torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    cfg=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype=dtype)
    base=AutoModelForCausalLM.from_pretrained(str(a.base),local_files_only=True,trust_remote_code=False,device_map={'':0},quantization_config=cfg,torch_dtype=dtype)
    base.config.use_cache=False
    base=prepare_model_for_kbit_training(base,use_gradient_checkpointing=True)
    net=get_peft_model(base,LoraConfig(r=8,lora_alpha=16,lora_dropout=.05,bias='none',target_modules=['q_proj','v_proj'],task_type='CAUSAL_LM'))
    params=[p for p in net.parameters() if p.requires_grad]
    optimizer=torch.optim.AdamW(params,lr=8e-5)
    def loss(example):
        x,y=[torch.tensor([v],device='cuda',dtype=torch.long) for v in example]
        value=net(input_ids=x,attention_mask=torch.ones_like(x),labels=y).loss
        if not torch.isfinite(value).item():raise RuntimeError('nonfinite loss')
        return value
    @torch.no_grad()
    def evaluate():
        net.eval()
        return sum(float(loss(y)) for y in ys)/len(ys)
    baseline=evaluate();net.train()
    limit=min(len(xs)*a.epochs,a.steps or len(xs)*a.epochs)
    steps=0;log=[]
    for epoch in range(a.epochs):
        rng.shuffle(xs)
        for x in xs:
            optimizer.zero_grad(set_to_none=True);value=loss(x);value.backward()
            torch.nn.utils.clip_grad_norm_(params,1.0,error_if_nonfinite=True);optimizer.step()
            steps+=1;log.append(float(value.detach()));print('step',steps,'/',limit,log[-1],flush=True)
            if steps==limit:break
        if steps==limit:break
    final=evaluate()
    a.out.mkdir(parents=True,exist_ok=False)
    net.save_pretrained(str(a.out),safe_serialization=True)
    report={'steps':steps,'all_examples_seen':steps>=len(xs),'train_loss':log,'base_valid_loss':baseline,'adapter_valid_loss':final,'source':a.base.name,'train_hash':hashlib.sha256(a.train.read_bytes()).hexdigest(),'eval_hash':hashlib.sha256(a.valid.read_bytes()).hexdigest()}
    (a.out/'run.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print('Saved candidate only. Loss before, after:',baseline,final)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--train',type=Path,default=HERE/'seed-train.jsonl')
    p.add_argument('--valid',type=Path,default=HERE/'seed-valid.jsonl')
    p.add_argument('--base',type=Path)
    p.add_argument('--out',type=Path,default=HERE/'candidate')
    p.add_argument('--epochs',type=int,default=1)
    p.add_argument('--steps',type=int,default=0,help='0 uses all examples for all epochs')
    op=p.add_mutually_exclusive_group()
    op.add_argument('--fit',action='store_true')
    op.add_argument('--eval-port',type=int)
    a=p.parse_args()
    train=load(a.train);test=load(a.valid);validate(train,test)
    print('Validated',len(train),'train,',len(test),'validation. Project split OK.')
    if a.fit:tune(a,train,test)
    elif a.eval_port:score(test,a.eval_port,a.out)
    else: print('Check only. No Qwen training.')
