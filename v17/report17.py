"""Check all signed pairs against independent full-page inference and report size."""
import statistics,json,shutil
from core17 import cases
from model17 import HERE,OUT,H,V17,V16,check,DECODER,base
from prepare import prepare
def distribution(rows):
    def metrics(field):
        values=[r[field] for r in rows]
        return [min(values),statistics.median(values),max(values)]
    return dict(n=len(rows),bytes=metrics('bytes'),vbytes=metrics('vbytes'),
                under10000=sum(r['bytes']<10000 for r in rows))
def run():
    m=V17();prior=V16()
    core=json.loads((OUT/'core.json').read_bytes())
    rows=core.pop('rows')
    corpus=prepare()
    check(corpus==(HERE/'corpus.json').read_text(),'corpus drift')
    check(core['model']==m.pin.hex() and cases()==[r['q'] for r in rows],'fixture mismatch')
    train={q for _,_,group in json.loads(corpus) for q,f,a in group}
    targets={' '.join(a) for _,_,group in json.loads(corpus) for q,f,a in group}
    seen=train|{r['q'] for r in rows[:1528]}
    for f in ('eval.txt',):seen.update(l.split('|')[1] for l in (HERE/f).read_text().splitlines())
    blind=[s.split('|') for s in (HERE/'blind.txt').read_text().splitlines()]
    assert len(rows)==2029 and [t for t,q in blind]==m.names[:99]
    questions=[];counts=[];neurons=[]
    headers=['height','funding','txid','wtxid','expert','bytes','vbytes','program_sha256']
    receipts=['\t'.join(headers)]
    for i,r in enumerate(rows):
        q=r['q'];j,_,ans=m.dense(q)
        check((j,ans)==(r['ids'][0]-1,r['answer']),'reference mismatch')
        stats={};code=m.program(q,stats=stats)
        check(H(code).hex()==r['program_sha256'] and len(code)+503+2*len(q)==r['bytes'],'size or script drift')
        counts.append(stats['scored']);neurons.append(stats['neurons'])
        receipts.append('\t'.join(str(r[f]) for f in headers))
        if i>=1930:
            topic,prompt=blind[i-1930];assert q==prompt
            k,_,old=prior.dense(q)
            questions.append(dict(q=q,expected=topic,v16_topic=m.names[k],v17_topic=m.names[j],
                v16=old,v17=ans,seen_exact=q in seen,training_answer=ans in targets,bytes=r['bytes']))
    def score(qs):return dict(n=len(qs),v16=sum(r['v16_topic']==r['expected'] for r in qs),
                             v17=sum(r['v17_topic']==r['expected'] for r in qs),
                             novel_text=sum(not r['training_answer'] for r in qs))
    core.update(decoder=DECODER,all_pairs=distribution(rows),prior_1528=distribution(rows[:1528]),
                stress=distribution(rows[504:1528]),blind=distribution(rows[1930:]),
                topic_score=score(questions),unseen_exact=score([q for q in questions if not q['seen_exact']]),
                dense_matches=len(rows),scored_range=[min(counts),max(counts)],dynamic_logits=[min(neurons),max(neurons)])
    out=OUT/'results';out.mkdir(exist_ok=True)
    for name,content in [('summary.json',json.dumps(core,indent=2)),('receipts.tsv','\n'.join(receipts)),
                         ('answers.jsonl','\n'.join(json.dumps(x,ensure_ascii=True) for x in questions))]:
        (out/name).write_text(content+'\n')
    shutil.copy(OUT/'duration.json',out)
    print({k:v for k,v in core.items() if k not in ['rejected','blocks','pub']})
if __name__=='__main__':run()
