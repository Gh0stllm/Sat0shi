"""Run extra optimizer steps on CPU, leaving the pinned checkpoint untouched."""
import json,tempfile,shutil,hashlib
from pathlib import Path
from model17 import V17,HERE,OUT
from refine import extend
import fit

def probe():
    m=V17()
    corpus=json.loads((HERE/'corpus.json').read_text())
    train=[(i,q,' '.join(a)) for i,(_,_,rs) in enumerate(corpus) for q,_,a in rs]
    dev=[l.split('|')[1] for l in (HERE/'eval.txt').read_text().splitlines()]
    rows=[]
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        fit.ROOT=Path(tmp)
        shutil.copy(HERE/'corpus.json',fit.ROOT)
        for steps in [112,448,1792]:
            fit.STEPS=steps
            decoder=fit.train()
            m.student=[extend(g,c) for g,c in zip(decoder,corpus)]
            pred=[m.dense(q)[2] for q in dev]
            if not rows:reference=pred
            row=dict(steps=steps,teacher_exact=sum(m.dense(q)[2]==a for i,q,a in train),
                     teacher_total=len(train),changed_vs_112=sum(a!=b for a,b in zip(reference,pred)),
                     dev_total=len(dev),decoder_sha256=hashlib.sha256((fit.ROOT/'local-data/decoder.json').read_bytes()).hexdigest())
            print(row,flush=True);rows.append(row)
    (OUT/'duration.json').write_text(json.dumps(rows,indent=2)+'\n')
if __name__=='__main__':probe()
