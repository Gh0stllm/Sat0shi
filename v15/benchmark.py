"""Public evidence and comparisons. No evaluation data used by the trainer."""
import json,statistics
from pathlib import Path
from model15 import V15,HERE,OUT,active,base,trace,compile_slot,K,D,NUM,build,H,check
from encode14 import Model
from learn import fit,predict
from core15 import cases
from audit import contexts

def worst(c):
    def path(j):
        if j not in c.nodes:return 0
        return len(compile_slot(-1,0,c.slots[0][3],[(c.nodes[j],1)],{},True))+max(path(2*j),path(2*j+1))
    # <= half the coefficients, then DUP ADD, total pick, SUB, optional
    # NEGATE, DUP ADD, at most 2-byte centering constant, ADD ADD.
    d=max(len(p) for v in c.picks.values() for p in v)
    row=1+(D//2)*(d+1)+2+d+1+1+2+max(len(NUM[x]) for x in range(-D,D+1))+2
    return dict(shared=len(c.code),projection=len(c.hidden),guard=path(1),
                dot_products=row*K,auth_scratch=40,literals=192,pin_drop=34,wire=432)

def main():
    c=V15();old=Model()
    assert build()==(HERE.parent/'regtest/generator.tapscript').read_bytes()
    report=json.loads((OUT/'core.json').read_bytes())
    assert report['model']==c.pin.hex()
    rows=report.pop('rows');qs=cases()
    assert [r['q'] for r in rows]==qs
    dec=fit()
    past=[json.loads(l) for l in (HERE.parent/'v14/evidence/comparison.jsonl').read_text().splitlines()]
    blind=[l.split('|')[0] for l in (HERE/'blind.txt').read_text().splitlines()]
    assert blind==base.TOPICS
    overlap=sorted(set(qs[len(past):len(past)+99]).intersection(qs[:len(past)]))
    print(overlap,flush=True)
    keys=[','.join(map(str,sorted(c.ids[w] for w in active(c.adapter.words,q)))) for q in qs]
    wanted=set(keys)
    with (OUT/'train.keys').open() as f:seen={k for l in f if (k:=l.strip()) in wanted}
    ctl=contexts(qs)
    def direct(row,above):
        return (b'\x00'+b''.join(p+(b'\x93' if v else b'\x94') for p,v in zip(c.picks[above][1:],row))+
            b'\x76\x93'+NUM[D-2*int(row.sum())]+b'\x93\x93')
    pairs=[];receipts=['height\tfunding_txid\texecution_txid\twtxid\texpert\tbytes\tvbytes']
    for n,r in enumerate(rows):
        q=r['q'];i=c.route(q);assert i==r['expert']
        def classify(ablate=False):
            ix=int(trace(c.program(i,probe=True,ablate=ablate),[q])[0])-1
            return c.names[ix]
        topic=classify()
        simple=classify(True)
        c.head=direct
        assert classify()==topic
        del c.head
        assert predict(dec,c.names.index(topic),ctl[n][1])==r['ids']
        if n<len(past):
            v=past[n]
            expected=v['expected'];prev=v['topic14'];answer=v['v14']
        else:
            j,_,answer=old.evaluate(q)
            prev=c.names[int(trace(old.program(j,probe=True),[q])[0])-1]
            expected=blind[n-len(past)] if n<len(past)+99 else None
        section='probes' if n<43 else 'development' if n<89 else 'legacy' if n<188 else 'alternate' if n<len(past) else 'fresh' if expected else 'extra'
        pairs.append(dict(section=section,q=q,expected=expected,seen=keys[n] in seen,prior_test=keys[n] in keys[:len(past)],
                          topic14=prev,topic15=topic,without_bank=simple,v14=answer,v15=r['answer']))
        assert r['bytes']==432+r['script']
        receipts.append('\t'.join(str(r[k]) for k in ('height','funding','txid','wtxid','expert','bytes','vbytes')))
    def results(arr):
        return dict(n=len(arr),changed_by_bank=sum(r['topic15']!=r['without_bank'] for r in arr),
                    **{key:sum(r[key]==r['expected'] for r in arr) for key in ['topic14','topic15','without_bank']})
    quality={}
    for group in ['development','legacy','alternate','fresh']:
        arr=[r for r in pairs if r['section']==group]
        quality[group]=dict(all=results(arr),unseen=results([r for r in arr if not r['seen'] and (group!='fresh' or not r['prior_test'])]))
    def sizes(key):
        values=[r[key] for r in rows]
        return [min(values),statistics.median(values),max(values)]
    bound=worst(c)
    assert sum(bound.values())<100000
    report.update(training=json.loads((OUT/'training.json').read_bytes()),quality=quality,
        repeat_questions=overlap,signed_pairs=len(rows),active_signs=K*D,upper_bound=sum(bound.values()),bound=bound,
        min_median_max={k:sizes(k) for k in ['bytes','vbytes','script']},direct_checks=len(rows))
    target=OUT/'results';target.mkdir(exist_ok=True)
    (target/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    (target/'receipts.tsv').write_text('\n'.join(receipts)+'\n')
    (target/'answers.jsonl').write_bytes(b''.join(base.compact(r)+b'\n' for r in pairs))
    print(quality,report['upper_bound'],report['min_median_max'])
if __name__=='__main__':main()
