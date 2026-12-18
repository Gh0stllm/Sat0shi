"""Bitcoin Core validation on a disconnected private regtest pair."""
from contextlib import closing
from train14 import base,OUT,DEPTH,N,compact
from encode14 import Model, Commitment, tapleaf, branch, read
from node import node
from regtest import spend,FUND
from wire import H
from wire_auth import Author,check,vb
from generate import trace,decode_trace
from learn import render
import json,time,sys

def check_witness(tx,c,bank):
    vin,=tx['vin']
    a,b,*chars,sig,code,proof=map(bytes.fromhex,vin['txinwitness'])
    check(a==b==b'' and all(len(x)==1 for x in chars),'input format')
    raw=b''.join(chars)
    check(tx['vout'][1]['scriptPubKey']['hex']=='6a20'+H(raw).hex(),'signed digest')
    q=raw.decode('ascii')
    i=c.select(q)
    check(code==bank.codes[i] and proof==bank.control(i),'model or route mismatch')
    h=tapleaf(code)
    for offset in range(33,len(proof),32):
        h=branch(h,proof[offset:offset+32])
    check(h==bank.root,'wrong root')
    return i,q,code[34:]

def reject(rpc,author,bank,c,prev,q):
    i=c.select(q)
    cases=[('branch '+str(k),q,i^(1<<k),{}) for k in range(DEPTH)]
    cases.extend([('bad proof',q,i,dict(damage=True)),
        ('scratch A',q,i,dict(scratch=(b'\x01',b''))),
        ('scratch B',q,i,dict(scratch=(b'',b'\x01'))),
        ('injected answer',q,i,dict(scratch=(b'',b'',b'\xff'))),
        ('words','a '*15,i,{}),('bytes','a '*48+'a',i,{}),
        ('empty','',i,{}),('long word','a'*16,i,{})])
    rejected={}
    for name,p,j,kw in cases:
        invalid=spend(author,bank,prev,0,p,j,**kw)
        entry,=rpc('testmempoolaccept',[invalid[0].hex()])
        check(not entry['allowed'],name)
        rejected[name]=entry['reject-reason']
        if name.startswith('branch'):check('NUMEQUALVERIFY' in rejected[name].upper(),name)
    return rejected

def suite(c):
    # Exercise all parents, with rarest routing depths first in each bucket.
    by_parent={}
    for i,key in enumerate(c.order):
        p=c.parent(i)
        if p not in by_parent or key.bit_length()!=DEPTH+1:by_parent[p]=i
    assert len(by_parent)==base.BINS
    reps=[c.reps[i] for i in by_parent.values()]
    test=[l.split('\t')[1] for f in ['holdout.tsv','final.tsv'] for l in (base.ROOT/f).read_text().splitlines()]
    limits=['bitcoin'*2+' '+('a '*12)+'node'+' '*53,'bitcoin '*12,'a']
    return reps+base.read('probes.json')+test+limits

def run(question=None):
    start=time.monotonic()
    c=Model()
    qs=[question] if question else suite(c)
    if question:c.select(question)
    with closing(Author()) as author:
        bank=Commitment(c,author.pub)
        print('Committed',len(bank.lengths),'leaves, largest',max(bank.lengths),flush=True)
        inputs=[(FUND,bank.spk)]*len(qs)
        with node(inputs) as (a,prev,addr),node(inputs) as (b,second,_) :
            check(second==prev and not a('getpeerinfo') and not b('getpeerinfo'),'isolation')
            report=dict(network='regtest',core=a('getnetworkinfo')['subversion'],
                root=bank.root.hex(),pub=author.pub.hex(),script=bank.spk.hex(),
                control_bytes=len(bank.control(0)),leaf_count=N,bytes_all_scripts=sum(bank.lengths),
                largest=max(bank.lengths),responder_transactions=0,answer_inputs=0,
                rejected={} if question else reject(a,author,bank,c,prev,qs[0]),
                wrong_routes=0,blocks=[],rows=[])
            folder=OUT/'blocks'/bank.root.hex()
            folder.mkdir(parents=True,exist_ok=True)
            pending={};weight=0
            def mine():
                tip=a('generatetoaddress',1,addr)[0]
                raw=a('getblock',tip,0)
                check(b('submitblock',raw) is None and b('getbestblockhash')==tip,'node disagreement')
                block=b('getblock',tip,2)
                (folder/(str(block['height'])+'.block')).write_bytes(bytes.fromhex(raw))
                check(len(block['tx'])==len(pending)+1,'template')
                report['blocks'].append([block['height'],tip,len(pending)])
                for rec in block['tx'][1:]:
                    row=pending.pop(rec['txid'])
                    i,q,program=check_witness(rec,c,bank)
                    check((i,q,rec['hash'])==(row['expert'],row['q'],row['wtxid']),'tx mismatch')
                    row['height']=block['height']
                    if question or row['n']>=base.BINS:
                        ids=decode_trace(trace(program,[q])[0],c.labels)
                        row.update(ids=ids,answer=render(c.labels,ids))
                        if question:print(row['expert'],row['txid'],row['answer'])
                check(not pending,'missing reveal')
                if len(report['blocks'])%20==0: print('confirmed',len(report['rows']),flush=True)
            for n,q in enumerate(qs):
                i=c.select(q)
                if not question and n<base.BINS:
                    check(c.parent(i)==n,'parent order')
                    bad=spend(author,bank,prev,n,q,i^(1<<(n%DEPTH)))
                    denied,=a('testmempoolaccept',[bad[0].hex()])
                    check(not denied['allowed'] and 'NUMEQUALVERIFY' in denied['reject-reason'].upper(),'wrong expert')
                    report['wrong_routes']+=1
                signed=spend(author,bank,prev,n,q,i)
                if weight+signed[3]>3700000:mine();weight=0
                raw=signed[0].hex()
                allowed,=a('testmempoolaccept',[raw])
                check(allowed['allowed'],str(allowed))
                txid=a('sendrawtransaction',raw)
                check(txid==signed[1][::-1].hex(),'txid')
                row=dict(n=n,q=q,expert=i,txid=txid,wtxid=signed[2][::-1].hex(),
                         weight=signed[3],vbytes=vb(signed),raw_bytes=len(signed[0]))
                report['rows'].append(row);pending[txid]=row;weight+=signed[3]
            if pending:mine()
            for rpc in (a,b):
                check(rpc('verifychain',4,0) and not rpc('getnetworkinfo')['networkactive'],'validation')
            report.update(seconds=round(time.monotonic()-start,2),verified_nodes=2)
            (OUT/('ask.json' if question else 'core.json')).write_bytes(compact(report))
            print(len(qs),'transactions',len(report['blocks']),'blocks',report['seconds'],'s')
if __name__=='__main__':run(sys.argv[1] if len(sys.argv)>1 else None)
