"""Bộ phân loại nhóm nghiệp vụ, hồi quy logistic đa lớp. Python 3.9+, chỉ thư viện chuẩn."""
import math,re,unicodedata,json,csv,random,hashlib
from pathlib import Path
from collections import Counter
D=Path(__file__).resolve().parent
def words(s):
    s=re.sub(r'^\s*(?:GET|POST|PUT|DELETE|PATCH|HTTP|OPTIONS|HEAD|SERVLET)\s+', '',s,flags=re.I)
    s=re.sub('([a-z])([A-Z])',r'\1 \2',s).lower().replace('đ','d')
    s=''.join(c for c in unicodedata.normalize('NFD',s) if unicodedata.category(c)!='Mn')
    ws=[x for x in re.findall('[a-z0-9]+',s) if len(x)>1 and not x.isdecimal() and x not in {'api','v1','v2','v3','nhat','health'}]
    return list(dict.fromkeys(ws+['_'.join(t) for t in zip(ws,ws[1:])]))
def vec(text,weight):
    v={w:weight[w] for w in words(text) if w in weight}
    norm=math.sqrt(sum(a*a for a in v.values())) or 1
    return {k:f/norm for k,f in v.items()}
def predict(m,text):
    v=vec(text,m['idf'])
    scores=sorted([(sum(m['coef'][k][i]*f for k,f in v.items()),label) for i,label in enumerate(m['names'])],reverse=True)
    gap=scores[0][0]-scores[1][0]
    return (scores[0][1] if gap>=m['gap'] else '?'),round(gap,3)
def data(filename):
    for line in (D/filename).read_text(encoding='utf-8-sig').splitlines():
        if line.strip() and not line.startswith('#'):
            yield [c.strip() for c in line.split('|')]
def fit():
    rows=[];names={};seen=set()
    for label,name,*phrases in data('nhom.txt'):
        assert label not in names and len(phrases)>=2 and label!='?'
        for phrase in phrases:
            key=tuple(words(phrase))
            assert key and key not in seen,phrase
            seen.add(key);rows.append((len(names),phrase))
        names[label]=name
    df=Counter(w for i,t in rows for w in words(t))
    idf={w:round(math.log((len(rows)+1)/(count+1))+1,6) for w,count in df.items()}
    coef={w:[0.0]*len(names) for w in idf}
    samples=[(i,vec(t,idf)) for i,t in rows]
    rng=random.Random(1729)
    for epoch in range(60):
        rng.shuffle(samples)
        for tgt,x in samples:
            logits=[sum(coef[w][i]*a for w,a in x.items()) for i in range(len(names))]
            exps=[math.exp(y-max(logits)) for y in logits]
            z=sum(exps)
            for w,value in x.items():
                for i,p in enumerate(exps):
                    coef[w][i]+=(0.45/(1+epoch*.035))*(value*((i==tgt)-p/z)-.001*coef[w][i])
    m=dict(names=names,idf=idf,coef={w:[round(s,6) for s in row] for w,row in coef.items()},gap=1.45,train=len(rows),sha256=hashlib.sha256((D/'nhom.txt').read_bytes()).hexdigest())
    test=[];held=set()
    for label,phrase in data('ktra.txt'):
        assert label=='?' or label in names
        key=tuple(words(phrase))
        assert key not in seen and key not in held,phrase
        held.add(key);guess,gap=predict(m,phrase)
        test.append([phrase,label,guess,gap,int(label==guess)])
    with (D/'ket-qua.csv').open('w',encoding='utf-8-sig',newline='') as out:
        wr=csv.writer(out);wr.writerow(['input','expected','predicted','margin','match']);wr.writerows(test)
    m['eval']={'total':len(test),'right':sum(r[4] for r in test),
        'unknown':sum(r[1]=='?' for r in test),'rejected':sum(r[1]==r[2]=='?' for r in test)}
    (D/'model.json').write_text(json.dumps(m,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    print('train:',len(rows),'labels:',len(names),'test:',m['eval'])
if __name__=='__main__':fit()
