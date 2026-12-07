"""Compare two Ollama model tags on the same reviewed holdout. Structural metrics, not semantic correctness."""
import argparse,json,re,time,urllib.request
from pathlib import Path
from prepare_dataset import validate

def main():
 p=argparse.ArgumentParser();p.add_argument('--test',type=Path,required=True);p.add_argument('--models',nargs='+',required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();rows=[validate(json.loads(l)) for l in a.test.read_text(encoding='utf-8').splitlines() if l.strip()];results=[]
 if not rows:raise ValueError('Empty holdout')
 for model in a.models:
  for row in rows:
   ctx='\n\n'.join(f"[E{i}] path={e['path']} lines={e['line_start']}-{e['line_end']}\n{e['content']}" for i,e in enumerate(row['evidence'],1));prompt={'model':model,'messages':[{'role':'system','content':'Answer only from supplied evidence. Cite [E#]. Abstain if insufficient.'},{'role':'user','content':row['instruction']+'\n\n'+ctx}],'stream':False,'options':{'temperature':0,'seed':42,'num_predict':1024},'think':False};start=time.monotonic();error=None
   try:
    with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:11434/api/chat',json.dumps(prompt).encode(),{'Content-Type':'application/json'}),timeout=180) as r:answer=json.load(r)['message']['content']
   except Exception as e:answer='';error=type(e).__name__
   actual=set(re.findall(r'\[E(\d+)\]',answer));expected=set(re.findall(r'\[E(\d+)\]',row['answer']));results.append({'id':row.get('id'),'model':model,'seconds':time.monotonic()-start,'answer':answer,'reference':row['answer'],'citation_ids_valid':bool(actual) and all(1<=int(x)<=len(row['evidence']) for x in actual),'citation_id_recall':len(expected&actual)/max(1,len(expected)),'error':error,'human_groundedness':None})
 a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8');print('Saved',len(results),'predictions; human factuality review required.')
if __name__=='__main__':main()
