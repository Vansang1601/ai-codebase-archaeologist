"""Create a local-only .env (never overwrite an existing config)."""
import argparse,secrets
from pathlib import Path

def main():
    p=argparse.ArgumentParser();p.add_argument('--model',default='qwen3:4b');p.add_argument('--embedding',default='');a=p.parse_args();root=Path(__file__).resolve().parents[1];env=root/'.env'
    if env.exists():print('.env already exists; no change made. Edit it manually.');return
    if any(c in a.model+a.embedding for c in '\r\n#'):raise ValueError('Invalid model tag')
    overrides={'AUTH_SECRET':secrets.token_urlsafe(48),'LLM_PROVIDER':'openai_compatible','LLM_BASE_URL':'http://host.docker.internal:11434/v1','LLM_API_KEY':'ollama','LLM_MODEL':a.model,'LLM_TIMEOUT':'180','EMBEDDING_MODEL':a.embedding,'NEXT_PUBLIC_API_BASE_URL':'','NEXT_PUBLIC_API_URL':'','ALLOW_DEV_LOGIN':'true','ENVIRONMENT':'development'}
    lines=(root/'.env.example').read_text(encoding='utf-8').splitlines();seen=set();out=[]
    for l in lines:
        key=l.split('=',1)[0] if '=' in l else ''
        if key in overrides:out.append(key+'='+overrides[key]);seen.add(key)
        else:out.append(l)
    out.extend(k+'='+v for k,v in overrides.items() if k not in seen);env.write_text('\n'.join(out)+'\n',encoding='utf-8');print('Created .env for LOCAL development only. Never commit this file.')
if __name__=='__main__':main()
