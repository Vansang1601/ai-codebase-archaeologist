"""Optional local Ollama embeddings. Preserve hash baseline; do not mix vector spaces."""
from __future__ import annotations
import json, math, os, urllib.request

def model_name():return os.getenv('EMBEDDING_MODEL','').strip()

def embed_batch(texts,model=None):
    model=model or model_name()
    if not model or not texts:return []
    if len(texts)>32:raise ValueError('Batch too large')
    base=os.getenv('EMBEDDING_BASE_URL','http://host.docker.internal:11434').rstrip('/')
    payload=json.dumps({'model':model,'input':texts,'truncate':True,'keep_alive':os.getenv('EMBEDDING_KEEP_ALIVE','15m')}).encode('utf-8')
    req=urllib.request.Request(base+'/api/embed',payload,{'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=max(1,min(90,float(os.getenv("EMBEDDING_TIMEOUT","60"))))) as response:
        raw=response.read(4*1024*1024+1)
    if len(raw)>4*1024*1024:raise ValueError('Embedding response too large')
    vectors=json.loads(raw)['embeddings']
    if not isinstance(vectors,list) or len(vectors)!=len(texts):raise ValueError('Embedding count mismatch')
    result=[];dim=None
    for vec in vectors:
        if not isinstance(vec,list) or not 1<=len(vec)<=4096 or any(not isinstance(x,(int,float)) or not math.isfinite(x) for x in vec):raise ValueError('Invalid embedding')
        if dim is None:dim=len(vec)
        if len(vec)!=dim:raise ValueError('Embedding dimensions mismatch')
        norm=math.sqrt(sum(x*x for x in vec));
        if not norm:raise ValueError('Zero embedding')
        result.append([x/norm for x in vec])
    return result

def pack(hash_vec,semantic_vec=None,model=None):
    return {'hash':hash_vec,'semantic':{'model':model,'vector':semantic_vec} if semantic_vec is not None else None}

def unpack(raw,model):
    data=json.loads(raw)
    if isinstance(data,list):return data,None
    if not isinstance(data,dict):return [],None
    sem=data.get('semantic'); return data.get('hash',[]),(sem.get('vector') if isinstance(sem,dict) and sem.get('model')==model else None)
