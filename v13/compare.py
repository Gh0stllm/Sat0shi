"""Compare replayed word IDs and blind topic labels. No grades used in training."""
from training import ROOT,OUT,TOPICS,features,examples,route,compact,BINS
from compiler import Compiler
from generate import trace,decode_trace
from learn import render,fit,predict
from audit import contexts
import json,statistics

def collect():
    c=Compiler()
    calibration=Compiler()
    calibration.model['experts']=[[] for _ in range(BINS)]
    raw=Compiler(calibrated=False)
    p=json.loads((ROOT.parent/'regtest/probes.json').read_bytes())
    test=[l.split('\t') for f in ['holdout.tsv','final.tsv'] for l in (ROOT/f).read_text().splitlines()]
    training={x for x,_,_ in examples()[0]}
    qs=p+[q for label,q in test]
    old=trace(c.v12,qs)
    base=contexts(qs)
    dec=fit()
    results=[]
    for n,q in enumerate(qs):
        t12,flags=base[n]
        i,ids,answer=c.evaluate(q)
        t13=int(trace(c.program(i,probe=True),[q])[0])-1
        prev=decode_trace(old[n],c.labels)
        assert predict(dec,t12,flags)==prev and predict(dec,t13,flags)==ids
        row=dict(q=q,expert=i,v12=render(c.labels,prev),v13=answer,
            topic12=dec['topics'][t12],topic13=dec['topics'][t13],overlap=features(q) in training,
            expected=test[n-len(p)][0] if n>=len(p) else None)
        for name,other in [('calibration_only',calibration),('unclamped',raw)]:
            topic=int(trace(other.program(i,probe=True),[q])[0])-1
            row[name]=dec['topics'][topic]
        if row['v12']!=answer:print('change',n,row['topic12'],row['topic13'],q)
        results.append(row)
    (OUT/'answers.json').write_bytes(compact(results))
    for label,split in [('development',results[len(p):len(p)+46]),('final',results[len(p)+46:])]:
        for key in ['topic12','calibration_only','unclamped','topic13']:
            for eligible in [split,[r for r in split if not r['overlap']]]:
                print(label,key,sum(r[key]==r['expected'] for r in eligible),len(eligible))
if __name__=='__main__':collect()
