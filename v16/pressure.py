"""Independent byte-pressure corpus. No Bitcoin node or approval needed."""
from model16 import V16,HERE,OUT,check
import json,random,statistics

def stresses():
    rng=random.Random(1616)
    items=('what how will why when where who bitcoin new first block fee transaction coin mining wallet key node proof private sign network time '
            'output input verify spend address payment miner reward send pay satoshi work hash public create signature original code paper double '
            'blockchain code halving change secret bit client data deposit pool founder creator').split()
    for n in range(1024):
        order=rng.sample(items,len(items))
        q=[]
        for word in order:
            if len(' '.join(q+[word]))<=96:q.append(word)
            if len(q)==14:break
        yield ' '.join(q)
if __name__=='__main__':
    c=V16()
    rows=[]
    for q in stresses():
        leaf=c.leaf(bytes(32),q)
        rows.append((len(leaf)+430,q))
    print(len(rows),statistics.median(b for b,q in rows),sum(b>=10000 for b,q in rows),sorted(rows,reverse=True)[:3])
    (OUT/'pressure.json').write_text(json.dumps(rows))
