"""Verified parquet -> response-only training examples. All sources are inert data."""
import hashlib,html,json,re,os,sys,random
import numpy as np
import pyarrow.parquet as pq
from tokenizers import Tokenizer
from acquire import HOME,ROOT,SOURCES,fetch
from fetch_model import MODEL
CACHE=ROOT.parent/'cache'
LENGTH=768
LIMITS={'btc':10000,'script':200,'general':30000,'coding':6000,'facts':80000}
SECRET=re.compile(r'(?:https?://|<\||\b[0-9a-fA-F]{64}\b|\b[5KL][1-9A-HJ-NP-Za-km-z]{50,51}\b|\b(?:bc1|xprv|xpub)[a-zA-Z0-9]{20,}|[\w.+-]+@[\w.-]+\.\w+|BEGIN .*PRIVATE KEY|\b(?:sk-|ghp_)\w{14,}|<think>)')
def clean(x):
    return html.unescape(re.sub(r'<[^>]+>',' ',x)).strip()
def pair(g,r):
    if g=='coding':
        if (r['average_test_score'] or 0)<.9:return
        return r['input'],r['output']
    if g=='general':
        if r['quality'] in ('poor','very poor','bad'):return
        conv=r['messages']
        for x,y in zip(conv,conv[1:]):
            if x['role']=='user' and y['role']=='assistant':return x['content'],y['content']
    if g=='facts' and r['answers']['text']:
        return 'Read the passage and give the short answer.\n'+r['context']+'\n'+r['question'],r['answers']['text'][0]
    if g=='script':return r['question'],r['answer']
    if g=='btc' and r['answers']:
        a=max(r['answers'],key=lambda t:(bool(t['selected']),t['pm_score'] or 0))
        return clean(r['question']),clean(a['text'])
def prompt(q):
    return '<|im_start|>user\n'+q+'<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n'
def convert(item,limit=None):
    g=item['group'];name=item['name']
    report=fetch(item)
    tokenizer=Tokenizer.from_file(str(MODEL/'tokenizer.json'))
    end=tokenizer.token_to_id('<|im_end|>')
    n=limit or LIMITS[g]
    randomizer=random.Random('v18-'+name)
    file=pq.ParquetFile(ROOT/report['name'])
    keep={'coding':['input','output','average_test_score'],'btc':['question','answers'],
          'facts':['context','question','answers'],'general':['messages','quality'],'script':['question','answer']}[g]
    buckets=list(range(file.num_row_groups));randomizer.shuffle(buckets)
    train=[];test=[];seen=set()
    for batch in file.iter_batches(batch_size=512,row_groups=buckets,columns=keep,use_threads=False):
        raw=[]
        for r in batch.to_pylist():
            p=pair(g,r)
            if not p or not all(isinstance(v,str) for v in p):continue
            q,a=(v.strip() for v in p)
            if not q or not a or len(q)+len(a)>4900 or SECRET.search(q+a):continue
            key=hashlib.sha256(' '.join(q.lower().split()).encode()).digest()
            if key in seen:continue
            seen.add(key);raw.append((key,prompt(q),a))
        if not raw:continue
        encoded=tokenizer.encode_batch([x for _,p,a in raw for x in (p,a)],add_special_tokens=False)
        for (key,_,_),p,a in zip(raw,encoded[::2],encoded[1::2]):
            length=len(p.ids)+len(a.ids)+1
            if length>LENGTH or not a.ids or end in a.ids:continue
            row=np.zeros(LENGTH+2,dtype=np.int32)
            row[:2]=[len(p.ids),length];row[2:2+length]=p.ids+a.ids+[end]
            if key[0]<8:
                if len(test)<128:test.append(row)
            else:train.append(row)
            if len(train)>=n:break
        if len(train)>=n:break
    if not train:raise ValueError(name+' empty')
    CACHE.mkdir(exist_ok=True,parents=True)
    for split,arr in [('test',test),('train',train)]:
        tmp=CACHE/(name+'-'+split+'.tmp.npy')
        np.save(tmp,np.array(arr,dtype=np.int32).reshape((-1,LENGTH+2)))
        tmp.replace(CACHE/(name+'-'+split+'.npy'))
    report.update(train=len(train),heldout=len(test))
    (CACHE/(name+'.json')).write_text(json.dumps(report))
    print(name,report['rows'],len(train),len(test),flush=True)
    return report
if __name__=='__main__':
    if '--smoke' in sys.argv:
        for item in SOURCES:
            if item['name']==item['group']:convert(item,128)
    else:
        import concurrent.futures
        first=[i for i in SOURCES if i['name']==i['group']]
        tail=[i for i in SOURCES if i not in first]
        random.Random(180).shuffle(tail)
        with concurrent.futures.ProcessPoolExecutor(7) as pool:
            results=list(pool.map(convert,first+tail))
        (ROOT.parent/'verified.json').write_text(json.dumps(results,indent=2))
