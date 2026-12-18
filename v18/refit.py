"""Fit again on the GPU after explicit answer review. Record actual source mix."""
import json,hashlib
from pathlib import Path
import fit
from train18 import OUT,HOME
from distill import digest

def refit(tag='best'):
    d=OUT/(tag+'-student')
    info=json.loads((d/'distill.json').read_text())
    data=json.loads((d/'corpus.json').read_text())
    fixes=json.loads((HOME/'corrections.json').read_text())
    revised=0
    for name,_,rows in data:
        if name in fixes:
            for row in rows:
                row[-1]=fixes[name].split()
                revised+=1
    outputs={(r['j'],r['k']):r['answer'] for i in range(2) for r in map(json.loads,(OUT/(tag+str(i)+'.jsonl')).read_text().splitlines())}
    matched=sum(' '.join(r[-1])==outputs.get((j,k)) for j,(_,_,rows) in enumerate(data) for k,r in enumerate(rows))
    d=OUT/'reviewed';d.mkdir(exist_ok=True)
    (d/'corpus.json').write_text(json.dumps(data,separators=(',',':'))+'\n')
    fit.ROOT=d
    fit.train(True)
    info.update(edited_rows=revised,exact_teacher_rows=matched,decoder=digest(d/'local-data'/'decoder.json'),corpus=digest(d/'corpus.json'))
    (d/'distill.json').write_text(json.dumps(info,indent=2)+'\n')
    print(info)
if __name__=='__main__':refit()
