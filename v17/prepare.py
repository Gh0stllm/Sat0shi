"""Build the public student corpus without including any local node state."""
from pathlib import Path
import sys,json,re
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'v16'))
from model16 import V16
from network import words,STOP

def prepare():
    c=V16()
    items={k:[] for k in c.names}
    for file in ['teacher.txt','additional.txt','controls.txt']:
        for line in (HERE/file).read_text().splitlines():
            topic,*pairs=line.split('|')
            assert pairs and len(pairs)%2==0 and line.isascii()
            for q,a in zip(pairs[::2],pairs[1::2]):
                assert 1<=len(words(q))<=14 and len(q)<=96 and max(map(len,words(q)))<=15,q
                items[topic].append([q,sorted(c.flags(q)),a.split()])
    corpus=[]
    for name,rows in items.items():
        assert len(rows)>=2
        pool=set.union(*(set(f) for q,f,a in rows))-set.intersection(*(set(f) for q,f,a in rows))
        # Prefer domain words, then question type, then generic words.
        features=sorted(pool,key=lambda w:(w in STOP and w not in ('why','who','how','what','when','which'),-len(w),w))[:8]
        corpus.append([name,features,[[q,[int(w in f) for w in features],a] for q,f,a in rows]])
    return json.dumps(corpus,separators=(',',':'))+'\n'
if __name__=='__main__':(HERE/'corpus.json').write_text(prepare())
