"""Compare confirmed scripts with a dense oracle and measure old vs new topics."""
import statistics,json
from core16 import cases
from model16 import V16,HERE,OUT,base,H,check,trace
from model15 import active
from learn import render

def dist(values):return [min(values),statistics.median(values),max(values)]

def run():
    m=V16()
    core=json.loads((OUT/'core.json').read_bytes())
    check(core['model']==m.pin.hex(),'compile drift')
    rows=core.pop('rows')
    check([r['q'] for r in rows]==cases(),'order')
    prior=[json.loads(l) for l in (HERE.parent/'v15/evidence/answers.jsonl').read_text().splitlines()]
    fresh=[s.split('|') for s in (HERE/'blind.txt').read_text().splitlines()]
    assert [t for t,q in fresh]==m.names[:99]
    def prior_key(q):
        return ','.join(map(str,sorted(m.c.ids[f] for f in active(m.raw,q))))
    test_keys={prior_key(q) for t,q in fresh}
    with (HERE.parent/'v15/local-data/train.keys').open() as f:
        training={s for l in f if (s:=l.strip()) in test_keys}
    tested={prior_key(r['q']) for r in prior}
    scores=[];receipts=['height\tfunding_txid\texecution_txid\twtxid\texpert\tbytes\tvbytes\tprogram_sha256']
    counts=[];fail=[];details=[];extra=0
    for n,r in enumerate(rows):
        q=r['q'];j,_,answer=m.dense(q)
        check((j,answer)==(r['ids'][0]-1,r['answer']),'oracle mismatch '+q)
        stats={};code=m.program(q,stats=stats)
        check(H(code).hex()==r['program_sha256'],'wrong program')
        check(len(code)+73+len(q)*2+430==r['bytes'],'size')
        check(stats['scored']==99,'skipped topic')
        counts.append(stats['graphs']);extra+=stats['narrow']
        receipts.append('\t'.join(str(r[k]) for k in ('height','funding','txid','wtxid','expert','bytes','vbytes','program_sha256')))
        if n>=504:continue
        if n<len(prior):
            old=prior[n]
            label=old['expected'];v15=old['topic15'];prev=old['v15'];group='previous'
        elif n<392:
            label=None;v15=None;prev=None;group='extra'
        else:
            group='new' if n<491 else 'extra'
            label=fresh[n-392][0] if group=='new' else None
            _,_,prev=m.c.read(bytes(32),m.c.leaf(bytes(32),q))
            v15=m.names[int(trace(m.c.program(m.route(q),probe=True),[q])[0])-1]
        scores.append(dict(q=q,group=group,expected=label,v15=prev,v16=answer,topic15=v15,topic16=m.names[j],
             without_signs=m.names[m.dense(q,False)[0]],overlap=prior_key(q) in training|tested,
             serialized=r['bytes'],vbytes=r['vbytes']))
    def quality(sub):
        return dict(n=len(sub),**{k:sum(r[k]==r['expected'] for r in sub) for k in ('topic15','topic16','without_signs')})
    def sizes(sub):
        return dict(n=len(sub),bytes=dist([r['bytes'] for r in sub]),vbytes=dist([r['vbytes'] for r in sub]),
                    under_10kb=sum(r['bytes']<10000 for r in sub))
    new=[r for r in scores if r['group']=='new']
    core.update(all_pairs=sizes(rows),original_392=sizes(rows[:392]),questions_and_controls=sizes(rows[:504]),
                byte_pressure=sizes(rows[504:]),dense_matches=len(rows),decoder_counts=dist(counts),narrow_pages=extra,
                quality=dict(previous=quality([r for r in scores if r['group']=='previous' and r['expected']]),
                new=quality(new),filtered=quality([r for r in new if not r['overlap']])),
                same_program=[rows[i]['program_sha256'] for i in (491,492)])
    out=OUT/'results';out.mkdir(exist_ok=True)
    (out/'summary.json').write_text(json.dumps(core,indent=2)+'\n')
    (out/'receipts.tsv').write_text('\n'.join(receipts)+'\n')
    (out/'answers.jsonl').write_bytes(b''.join(base.compact(r)+b'\n' for r in scores))
    print(core['quality'],core['all_pairs'],core['original_392'],core['byte_pressure'],core['narrow_pages'])
if __name__=='__main__':run()
