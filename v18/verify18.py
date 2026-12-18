"""Validate adapter transfer, student commitments and independent regtest replay."""
import hashlib,json,statistics,struct
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
OUT=HERE/'local-data'
EVIDENCE=HERE/'evidence'

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def checked(flag,label):
    if not flag:raise ValueError(label)
def adapter(p):
    with p.open('rb') as f:
        n=struct.unpack('<Q',f.read(8))[0]
        checked(1<n<1000000,'metadata size')
        tensors=json.loads(f.read(n))
    values=np.memmap(p,offset=n+8,mode='r',dtype='<f4')
    checked(len(tensors)==144 and all(name.endswith(('.a','.b')) for name in tensors),'LoRA layout')
    checked(values.size==9437184 and np.isfinite(values).all(),'finite parameters')
    return sha(p)

def training():
    data=json.loads((OUT/'verified.json').read_text())
    sources=json.loads((HERE/'sources.json').read_text())
    checked(len(data)==len(sources)==59 and {r['sha256'] for r in sources}=={r['sha256'] for r in data},'data')
    log=[json.loads(l) for l in (OUT/'training.jsonl').read_text().splitlines()]
    valid=[x for x in log if x['event']=='validation']
    steps=[x for x in log if x['event']=='step']
    end=steps[-1]
    checked(valid[-1]['final'] and valid[-1]['active_seconds']>=3600,'incomplete hour')
    checked(valid[-1]['step']==end['step'] and sum(r[0] for r in end['counts'].values())==end['step']*32,'step accounting')
    best=min(valid[1:],key=lambda d:sum(d['loss'].values()))
    s=json.loads((HERE/'student/distill.json').read_text())
    checkpoints={k:adapter(OUT/(k+'.safetensors')) for k in ['best','final']}
    checked(s['checkpoint']==checkpoints['best'],'teacher digest')
    checked(all(s[k]==sha(HERE/'student'/(k+'.json')) for k in ['corpus','decoder']),'student digest')
    evaluations={}
    for name in ['base','best','final']:
        f=OUT/('eval-'+name+'.json')
        if f.is_file():evaluations[name]=json.loads(f.read_text())
    for key in ['best','final']:
        if key in evaluations:
            checked({k:v['sample_sha256'] for k,v in evaluations['base'].items()}==
                    {k:v['sample_sha256'] for k,v in evaluations[key].items()},'evaluation drift')
    report=dict(loaded=next(x for x in reversed(log) if x['event']=='loaded'),
                source_records=sum(t['rows'] for t in data),eligible=sum(t['train'] for t in data),
                validation=valid,best_step=best['step'],final_step=end,
                counts_order=['examples','input_and_output_tokens','supervised_tokens'],
                total=[sum(col) for col in zip(*end['counts'].values())],checkpoints=checkpoints,
                independent_token_losses=evaluations,student=s)
    EVIDENCE.mkdir(exist_ok=True)
    (EVIDENCE/'training.json').write_text(json.dumps(report,indent=2)+'\n')
    print('total',report['total'],'unique row IDs',end['unique'],'selected',best['step'])
    for key,records in evaluations.items():print(key,{g:round(v['nll'],4) for g,v in records.items()})

def script():
    from core18 import V18,cases
    from student_inputs import new_topics
    m=V18()
    c=json.loads((OUT/'core.json').read_text())
    rows=c.pop('rows')
    checked(c['network']=='regtest' and c['verified_nodes']==2 and c['model']==m.pin.hex(),'core pin')
    checked([r['q'] for r in rows]==cases(),'cases')
    checked(len(set(r['txid'] for r in rows))==len(rows),'duplicate tx')
    for h,b,n in c['blocks']:
        raw=(OUT/'blocks'/c['pub']/(str(h)+'.block')).read_bytes()
        checked(hashlib.sha256(hashlib.sha256(raw[:80]).digest()).digest()[::-1].hex()==b,'block hash')
    questions=[]
    blind=[l.split('|') for l in (HERE.parent/'v17'/'blind.txt').read_text().splitlines()]
    held={1930+i:t for i,(t,q) in enumerate(blind)}
    held.update({2029+3*i+2:t for i,(t,*_) in enumerate(new_topics(m))})
    receipts=['height\tfunding\ttxid\twtxid\texpert\tbytes\tvbytes\tprogram_sha256']
    for i,r in enumerate(rows):
        q=r['q'];j,_,answer=m.dense(q)
        checked((j,answer)==(r['ids'][0]-1,r['answer']),'dense mismatch')
        code=m.program(q)
        checked(len(code)+503+2*len(q)==r['bytes'] and hashlib.sha256(code).hexdigest()==r['program_sha256'],'bytes')
        receipts.append('\t'.join(str(r[k]) for k in receipts[0].split('\t')))
        if i in held:
            questions.append(dict(q=q,expected=held[i],selected=m.names[j],answer=answer,bytes=r['bytes']))
    def sizes(sub):
        x=[r['bytes'] for r in sub]
        return dict(n=len(x),min=min(x),median=statistics.median(x),max=max(x),under10k=sum(k<10000 for k in x))
    c.update(all=sizes(rows),prior=sizes(rows[:2029]),new=sizes(rows[2029:]),matches=len(rows))
    for name,subset in [('bitcoin',questions[:99]),('coding',questions[99:155]),('general',questions[155:])]:
        c[name]=dict(tested=len(subset),topic_matches=sum(r['selected']==r['expected'] for r in subset))
    EVIDENCE.mkdir(exist_ok=True)
    (EVIDENCE/'regtest.json').write_text(json.dumps(c,indent=2)+'\n')
    (EVIDENCE/'receipts.tsv').write_text('\n'.join(receipts)+'\n')
    (EVIDENCE/'answers.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in questions))
    print({k:v for k,v in c.items() if k in ['all','prior','new','bitcoin','coding','general']})
if __name__=='__main__':
    import sys
    if 'core' in sys.argv:script()
    else:training()
