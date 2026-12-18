"""Probe Core's actual policy boundary using distinct pooled learned terms.

This is a compiler capacity test. It does not add parameters to the model.
"""
from collections import Counter
from contextlib import closing
import json
from training import OUT, BINS, compact
from compiler import Bank, Compiler, branch, tapleaf
from wire import commit_root
from wire_auth import Author, push, check
from node import node
from regtest import FUND, spend

def run():
    c=Compiler()
    pooled=Counter()
    for expert in c.model['experts']:
        for j,term,v in expert:
            pooled[j,tuple(term)]+=v
    ranked=sorted(((j,t,v) for (j,t),v in pooled.items() if v),
                  key=lambda w:(-abs(w[2]),w[0],w[1]))
    q=json.loads((OUT/'representatives.json').read_bytes())[0]
    with closing(Author()) as author:
        bank=Bank(c,author.pub)
        def set_size(n):
            c.model['experts'][0]=ranked[:n]
            bank.codes[0]=push(author.pub)+b'\xad'+c.program(0)
            bank.levels[0][0]=tapleaf(bank.codes[0])
            for prev,nxt in zip(bank.levels,bank.levels[1:]):
                nxt[0]=branch(*prev[:2])
            bank.root=bank.levels[-1][0]
            bank.spk,bank.base=commit_root(bank.root)
            return bank.spk
        def weight(n):
            set_size(n)
            return spend(author,bank,bytes(32),0,q,0,measure_only=True)[3]
        low,high=0,1024
        while high<len(ranked) and weight(high)<=400000:
            low,high=high,min(len(ranked),2*high)
        assert weight(low)<=400000<weight(high)
        while high-low>1:
            mid=(low+high)//2
            if weight(mid)>400000:high=mid
            else:low=mid
        funding=[(FUND,set_size(n)) for n in (low,high)]
        rows=[]
        with node(funding) as (rpc,prev,addr):
            for idx,n in enumerate((low,high)):
                set_size(n)
                tx=spend(author,bank,prev,idx,q,0,measure_only=True)
                result,=rpc('testmempoolaccept',[tx[0].hex()])
                rows.append(dict(terms=n,weight=tx[3],allowed=result['allowed'],
                                 rejection=result.get('reject-reason')))
            assert rows[0]['allowed'] and not rows[1]['allowed']
            assert rows[1]['rejection']=='tx-size'
        report=dict(policy_probe=rows,pooled_nonzero=len(ranked),
                    projection_same_mix=low*BINS,
                    experts_at_this_density=(10**9+low-1)//low,
                    terms_needed_per_expert=(10**9+BINS-1)//BINS)
        print(report)
        (OUT/'capacity.json').write_bytes(compact(report))

if __name__=='__main__':run()
