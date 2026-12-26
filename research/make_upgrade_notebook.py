import json, hashlib, zipfile, textwrap, tempfile, os
from pathlib import Path

folder=Path(__file__).resolve().parent/'Upgrade_Kaggle'
archive=folder/'Archie_Upgrade.zip'
with zipfile.ZipFile(archive) as z:
    fingerprint=hashlib.sha256(z.read('upgrade_sha256.json')).hexdigest()
cells=[]
def cell(source, md=False):
    source=textwrap.dedent(source).strip()
    c=dict(cell_type='markdown' if md else 'code',metadata={},id='step-'+str(len(cells)),source=source.splitlines(True))
    if not md:
        compile(source,'<cell>','exec')
        c.update(outputs=[],execution_count=None)
    cells.append(c)

cell("""# Archie · Học tiếp từ Final-633
**Kaggle** — Tạo Dataset riêng tư từ Archie_Upgrade.zip. Import notebook, chọn Add Input để gắn dataset đó, bật Internet và GPU T4 hoặc mạnh hơn, rồi Run All. Chỉ dùng GPU 0. Cần tải trọng số gốc Qwen 7B. Không cần upload adapter riêng.

Một epoch trên 61 mẫu mới, gồm 22 mẫu từ mã nguồn dự phòng và 39 tình huống mô phỏng. Khởi tạo từ trọng số LoRA cũ với optimizer mới. Không dùng lại 633 câu cũ. Validation 11 và test 16 đều mô phỏng. Không dùng test để chỉnh tham số. Chỉ chạy test sau khi lưu adapter. Tải Archie_Upgrade_adapter.zip trong Output. Không tự triển khai lên website.""",True)
cell(r'''
import hashlib, json, os, sys, zipfile, tempfile, subprocess, math
from pathlib import Path
os.environ.update(CUDA_VISIBLE_DEVICES='0', TOKENIZERS_PARALLELISM='false', HF_HUB_DISABLE_TELEMETRY='1')
INPUT=Path('/kaggle/input')
WORK=Path('/kaggle/working')
def sha(data):
    return hashlib.sha256(data).hexdigest()
expected='FINGERPRINT'
matches=[p for p in INPUT.rglob('upgrade_sha256.json') if sha(p.read_bytes())==expected]
if matches:
    data=matches[0].parent
else:
    candidates=list(INPUT.rglob('Archie_Upgrade.zip'))
    assert candidates, 'Attach the correct Archie_Upgrade.zip as a Kaggle Dataset'
    data=Path(tempfile.mkdtemp())
    with zipfile.ZipFile(candidates[0]) as z:
        manifest=z.read('upgrade_sha256.json')
        assert sha(manifest)==expected, 'Wrong ZIP version'
        (data/'upgrade_sha256.json').write_bytes(manifest)
        for name in json.loads(manifest):
            target=data/name
            assert data in target.resolve().parents
            target.parent.mkdir(exist_ok=True,parents=True)
            target.write_bytes(z.read(name))
hashes=json.loads((data/'upgrade_sha256.json').read_bytes())
for name,h in hashes.items():
    assert sha((data/name).read_bytes())==h, name
parent=data/'parent'
identity=json.loads((parent/'identity.json').read_bytes())
config=json.loads((parent/'adapter_config.json').read_bytes())
assert config['base_model_name_or_path']==identity['model'] and config['r']==16 and config['lora_alpha']==32
audit=json.loads((data/'upgrade_audit.json').read_bytes())
def rows(split):
    result=list(map(json.loads,(data/(split+'.jsonl')).read_bytes().splitlines()))
    assert len(result)==audit['splits'][split]['count']
    return result
train,valid=rows('train'),rows('validation')
assert len(train)==61 and len(valid)==11
assert set(r['repository'] for r in train).isdisjoint(r['repository'] for r in valid)
print(identity['model'],identity['revision'],audit['splits']['train'])
'''.replace('FINGERPRINT',fingerprint))
cell('''### Chuẩn bị môi trường
Dùng phiên bản thư viện ghi trong lần chạy Final-633. Giữ PyTorch và CUDA do Kaggle cấp. Nếu đã import thư viện mô hình trong phiên khác, khởi động lại kernel sạch trước khi chạy.''',True)
cell(r'''
from importlib.metadata import version, PackageNotFoundError
def installed(name):
    try: return version(name)
    except PackageNotFoundError: return ''
packages=['transformers','peft','accelerate','bitsandbytes']
needs=[p+'=='+identity['software'][p] for p in packages if installed(p)!=identity['software'][p]]
if needs:
    subprocess.check_call([sys.executable,'-m','pip','install','-q',*needs])
import torch, random
from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig, set_seed
from peft import PeftModel, prepare_model_for_kbit_training, get_peft_model_state_dict
from safetensors.torch import load_file
assert torch.cuda.is_available(), 'Enable GPU in Kaggle Settings'
print(torch.cuda.get_device_name(), {p:version(p) for p in ['torch',*packages]})
seed=42
set_seed(seed)
model_id,rev=identity['model'],identity['revision']
tokenizer=AutoTokenizer.from_pretrained(model_id,revision=rev,trust_remote_code=False)
''')
# Reuse the same chat template, history and loss masking as Final-633.
src=(folder.parent/'train_lora.py').read_text('utf8')
cell(src[src.index('SYSTEM_PROMPT ='):src.index('def validate_checkpoint') if 'def validate_checkpoint' in src else src.index('def ',src.index('return {"input_ids"'))])
cell(r'''
def encode_all(samples):
    encoded=[encode_example(r,tokenizer) for r in samples]
    longest=max(len(x['input_ids']) for x in encoded)
    print(len(samples),'examples, maximum tokens',longest)
    assert longest<=1024 and all(any(y!=-100 for y in x['labels']) for x in encoded)
    return encoded
training,validation=map(encode_all,(train,valid))
dtype=torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
quant=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',
    bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype=dtype)
base=AutoModelForCausalLM.from_pretrained(model_id,revision=rev,quantization_config=quant,
    device_map={'':0},trust_remote_code=False)
assert base.is_loaded_in_4bit
base.config.use_cache=False
base=prepare_model_for_kbit_training(base,gradient_checkpointing_kwargs={'use_reentrant':False})
model=PeftModel.from_pretrained(base,str(parent),is_trainable=True)
weights=load_file(str(parent/'adapter_model.safetensors'))
def state():
    return get_peft_model_state_dict(model,save_embedding_layers=False)
initial=state()
assert len(weights)==392 and initial.keys()==weights.keys()
assert all(torch.equal(t.cpu(),weights[k]) for k,t in initial.items()), 'Parent mismatch'
params=[v for k,v in model.named_parameters() if v.requires_grad]
assert params and all('lora_' in k for k,v in model.named_parameters() if v.requires_grad)
model.print_trainable_parameters()
''')
cell("""### Đo loss và huấn luyện
Chỉ tính loss trên câu trả lời cuối. Một lượt xáo trộn, batch 1, tích lũy 4, learning rate 2e-5 cố định. So sánh validation trước và sau. Nếu loss tăng, giữ adapter cũ trong lúc kiểm tra thủ công.""",True)
cell(r'''
def loss_of(example):
    batch={k:torch.tensor([v],device='cuda',dtype=torch.long) for k,v in example.items()}
    with torch.autocast('cuda',dtype=dtype):
        loss=model(**batch).loss
    if not torch.isfinite(loss): raise FloatingPointError('nonfinite loss')
    return loss

@torch.no_grad()
def evaluate(dataset):
    model.eval()
    return sum(loss_of(x).item() for x in dataset)/len(dataset)

before=evaluate(validation)
print('Final-633 validation',before)
''')
cell(r'''
assert all(torch.equal(t.cpu(),weights[k]) for k,t in state().items()), 'Reload original adapter before rerunning'
lr,accum=2e-5,4
opt=torch.optim.AdamW(params,lr=lr,weight_decay=0.0)
scaler=torch.amp.GradScaler('cuda',enabled=dtype==torch.float16,init_scale=1024)
order=random.Random(seed).sample(training,len(training))
model.train()
trace=[]
for start in range(0,len(order),accum):
    block=order[start:start+accum]
    opt.zero_grad(set_to_none=True)
    values=[]
    for example in block:
        loss=loss_of(example)
        values.append(loss.item())
        scaler.scale(loss/len(block)).backward()
    scaler.unscale_(opt)
    torch.nn.utils.clip_grad_norm_(params,1.0,error_if_nonfinite=True)
    scaler.step(opt)
    scaler.update()
    trace.append(sum(values)/len(values))
    print('step',len(trace),'loss',round(trace[-1],4))
opt.zero_grad(set_to_none=True)
assert len(trace)==math.ceil(len(training)/accum)
assert any(not torch.equal(t.cpu(),weights[k]) for k,t in state().items())
assert all(torch.isfinite(t).all() for t in params)
after=evaluate(validation)
print('validation',before,'→',after)
if after>before: print('Cảnh báo: validation loss tăng. Cần kiểm tra trước khi thay model.')
''')
cell(r'''
dest=Path(tempfile.mkdtemp())/'adapter'
model.save_pretrained(dest,safe_serialization=True,save_embedding_layers=False)
tokenizer.save_pretrained(dest)
saved=load_file(str(dest/'adapter_model.safetensors'))
assert saved.keys()==weights.keys() and all(torch.equal(t.cpu(),saved[k]) for k,t in state().items())
metrics=dict(model=model_id,revision=rev,parent_sha256=hashes['parent/adapter_model.safetensors'],
    manifest=expected,seed=seed,lr=lr,accumulation=accum,epochs=1,train_count=len(train),
    step_losses=trace,validation_before=before,validation_after=after,
    software={p:version(p) for p in ['torch',*packages]},peak_memory_mib=torch.cuda.max_memory_allocated()/2**20)
def export():
    (dest/'training_log.json').write_text(json.dumps(metrics,indent=2))
    checks={p.name:sha(p.read_bytes()) for p in dest.iterdir() if p.is_file() and p.name!='SHA256.json'}
    (dest/'SHA256.json').write_text(json.dumps(checks,indent=2))
    target=WORK/'Archie_Upgrade_adapter.zip'
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for p in dest.iterdir():
            if p.is_file(): z.write(p,'adapter/'+p.name)
    with zipfile.ZipFile(target) as z: assert z.testzip() is None
    print(target,sha(target.read_bytes()))
export()
''')
cell(r'''
test=rows('test')
metrics['test_loss']=evaluate(encode_all(test))
metrics['test_count']=len(test)
print('Held-out mean example loss',metrics['test_loss'])
export()
from IPython.display import FileLink,display
display(FileLink('Archie_Upgrade_adapter.zip'))
''')
cell("""### Kiểm tra câu trả lời sau khi xuất
Các câu dưới đây dùng để đọc đối chiếu. Loss thấp không đảm bảo dẫn chứng chính xác. Adapter xuất ra là PEFT hoàn chỉnh sau học tiếp. Khi triển khai chỉ nạp một adapter, không cộng thêm Final-633.""",True)
cell(r'''
model.eval()
with torch.no_grad():
    for row in test[:3]:
        ids=tokenizer.apply_chat_template(training_messages(row),tokenize=True,
            add_generation_prompt=True,return_dict=False,return_tensors='pt').to('cuda')
        response=model.generate(input_ids=ids,attention_mask=torch.ones_like(ids),max_new_tokens=160,
            do_sample=False,use_cache=True,pad_token_id=tokenizer.eos_token_id)
        print(row['instruction'],tokenizer.decode(response[0,ids.shape[-1]:],skip_special_tokens=True),
              'Tham chiếu: '+row['answer'],sep='\n')
''')
nb=dict(nbformat=4,nbformat_minor=5,metadata=dict(kernelspec=dict(display_name='Python 3',name='python3',language='python'),
    language_info=dict(name='python')),cells=cells)
target=folder/'Archie_Upgrade.ipynb'
target.write_text(json.dumps(nb,ensure_ascii=False,indent=1),encoding='utf8')
def verify_local():
    tmp=str(folder.parent/"work"/"upgrade-check")
    Path(tmp).mkdir(exist_ok=True)
    ns={}
    exec(''.join(cells[1]['source']).replace('/kaggle/input',folder.as_posix()).replace('tempfile.mkdtemp()',repr(tmp)),ns)
    exec(''.join(cells[4]['source']),ns)
    class Mock:
        def apply_chat_template(self,messages,**options):
            return list(range(sum(len(m['content']) for m in messages)))
    for row in ns['train']+ns['valid']+ns['rows']('test'):
        labels=ns['encode_example'](row,Mock())['labels']
        assert sum(i!=-100 for i in labels)==len(row['answer'])
verify_local()
print(target)
