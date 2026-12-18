"""Build public distillation prompts and independent word features. No test prompts sent."""
from pathlib import Path
import json,sys
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE.parent/'v17'))
from model17 import V17
from network import words,STOP

def new_topics(m):
    lines=(BASE/'domains.txt').read_text().splitlines()
    alts=(BASE/'extra.txt').read_text().splitlines()
    assert len(lines)==len(alts)==112
    for i,(line,alt) in enumerate(zip(lines,alts)):
        group,cues,q=line.split('|');n,other,test=alt.split('|')
        assert int(n)==i
        rules=[' '.join(dict.fromkeys(m.key(w) for w in words(s))) for s in cues.split(',')]
        assert all(0<len(words(x))<=14 and max(map(len,words(x)))<=15 and x.isascii() and len(x)<=96 for x in (q,other,test))
        yield (group+str(i),rules,q,other,test)

def inputs():
    m=V17()
    items=json.loads((BASE.parent/'v17'/'corpus.json').read_text())
    for name,rules,q,other,_ in new_topics(m):
        fs=[m.flags(x) for x in [q,other]]
        features=sorted(fs[0]^fs[1],key=lambda w:(w in STOP,-len(w),w))[:8]
        items.append([name,features,[[x,[int(w in flags) for w in features],[]] for x,flags in zip([q,other],fs)]])
    return items
if __name__=='__main__':
    data=inputs()
    print(len(data),sum(len(x[2]) for x in data))
    (BASE/'local-data'/'requests.json').write_text(json.dumps(data,separators=(',',':')))
