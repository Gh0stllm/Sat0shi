"""Matched v13 inputs. Independently check direct and compact Script encodings."""
from encode14 import *
from train14 import ROOT, compact
from learn import fit,predict
from audit import contexts
from compiler import Compiler

def run():
    c=Model()
    earlier=[json.loads(l) for l in (base.ROOT/'evidence/comparison.jsonl').read_text().splitlines()]
    old_model=Compiler()
    decoder=fit()
    training={x for x,_,_ in base.examples()[0]}
    seen={features(r['q']) for r in earlier}
    for line in (ROOT/'alternate.tsv').read_text().splitlines():
        expected,q=line.split('\t')
        i,_,answer=old_model.evaluate(q)
        j=int(trace(old_model.program(i,probe=True),[q])[0])-1
        earlier.append(dict(q=q,expert=i,v13=answer,topic13=decoder['topics'][j],
                            expected=expected,overlap=features(q) in training or features(q) in seen))
    contexts13=contexts([r['q'] for r in earlier])
    rows=[]
    for old,(_,flags) in zip(earlier,contexts13):
        q=old['q']
        i,ids,a=c.evaluate(q)
        check(c.parent(i)==old['expert'],'different parent')
        check(c.evaluate(q,'direct')==(i,ids,a),'direct script differed')
        topic=int(trace(c.program(i,probe=True),[q])[0])-1
        check(predict(decoder,topic,flags)==ids,'decoder mismatch')
        rows.append(dict(q=q,expert=i,v13=old['v13'],v14=a,expected=old['expected'],
            topic13=old['topic13'],topic14=decoder['topics'][topic],overlap=old['overlap'],
            compact=len(c.program(i)),direct=len(c.program(i,'direct'))))
    (OUT/'comparison.jsonl').write_bytes(b''.join(compact(r)+b'\n' for r in rows))
    for group in (rows[43:89],rows[89:188],rows[188:],[r for r in rows[188:] if not r['overlap']]):
        print(len(group),{k:sum(r[k]==r['expected'] for r in group) for k in ['topic13','topic14']})
    print('medians',[int(np.median([r[k] for r in rows])) for k in ('compact','direct')])
    for n,r in enumerate(rows):
        if r['v13']!=r['v14']:print(n,r['topic13'],r['topic14'],r['q'])

if __name__=='__main__':run()
