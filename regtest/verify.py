"""Verify saved regtest blocks in Core, reconstruct exact templates, optionally display IDs."""
import json,os,sys,tempfile,subprocess
from pathlib import Path
from ask import FUND,GUARD,leaf_for
from node import node
from wire import HERE,H,commit,block
from wire_auth import lock,push,check,receiver,take
from run import GENESIS
from generate import build,lexicon,decode_trace,trace,render
from ask import PIN
def display(script,code):
    check(script.endswith(code) and H(code).hex()==PIN,'wrong executable')
    labels=lexicon(script[-len(code):])
    seq=decode_trace(trace(script)[0],labels)
    return seq,render(labels,seq)

def verify(folder,show,archive=None):
    rec=json.loads((folder/'report.json').read_text())
    pub=bytes.fromhex(rec['regtest_public_key'])
    entries=rec['questions']
    funding=[(FUND,commit(lock(pub))[0])]*len(entries)
    first=block(GENESIS,1,funding)[2][::-1].hex()
    code=build()
    check(H(code).hex()==PIN and (HERE/'generator.tapscript').read_bytes()==code,'program pin')
    parsed=[]
    with node(funding) as (rpc,_,_):
        blocks={};times={}
        for h in range(101,102+len(rec['blocks'])):
            check(rpc('submitblock',(folder/f'{h}.block').read_bytes().hex()) is None,'block rejected')
            check(rpc('getblockcount')==h,'height')
            if h>101:
                tip=rpc('getbestblockhash')
                check(tip==rec['blocks'][h-102]['block'],'hash')
                record=rpc('getblock',tip,2);times[h]=record['time']
                blocks[h]={t['txid']:t for t in record['tx'][1:]}
        check(rpc('verifychain',4,0),'chain verification')
        for i,item in enumerate(entries):
            height=item['height']
            check(height>=102,'order')
            txs=blocks[height]
            parent,spend=[txs.pop(txid) for txid in item['txids']]
            check(all(len(t['vin'])==len(t['vout'])==1 for t in (parent,spend)),'topology')
            pi=parent['vin'][0]; inp=spend['vin'][0]
            check(pi['txid']==first and pi['vout']==i and len(pi['txinwitness'])==3,'fixture input')
            check(inp['txid']==parent['txid'] and inp['vout']==0 and spend['hash']==item['wtxid'],'execution input')
            check(spend['vout'][0]['scriptPubKey']['hex']==receiver(pub).hex(),'destination')
            sig,leaf,control=map(bytes.fromhex,inp['txinwitness'])
            check(len(sig)==64 and commit(leaf)==(bytes.fromhex(parent['vout'][0]['scriptPubKey']['hex']),control),'leaf')
            header=push(pub)+GUARD
            check(leaf.startswith(header),'authorization')
            raw=parent['size']+spend['size']; vb=parent['vsize']+spend['vsize']
            check(parent['size']==item['commit_bytes'] and spend['size']==item['execution_bytes'] and
                  raw==item['total_bytes'] and vb==item['total_vB'],'size')
            value=FUND
            for tx in (parent,spend):
                after=round(tx['vout'][0]['value']*100_000_000)
                check(value-after==tx['vsize'],'fee')
                value=after
            post=leaf[len(header):]
            q=bytearray();idx=2
            while idx<len(post) and post[idx]==1:
                check(idx+1<len(post),'truncated literal')
                q.append(post[idx+1]);idx+=2
            q=bytes(q)
            check(q.decode('ascii')==item['question'],'different prompt')
            check(post[idx:]==code and leaf_for(pub,q,code)==leaf,'question or generator changed')
            if archive is not None:
                archive[spend['txid']]=dict(id=spend['txid'],commit=parent['txid'],inscription=None,
                      source='test',question=q.decode(),height=height,block=rec['blocks'][height-102]['block'],
                      bytes=raw,vbytes=vb,fee=vb,created=times[height],raw=spend['hex'],post=post)
            parsed.append((dict(question=q.decode(),block=height,total_bytes=raw,total_vB=vb,
                           program=H(code).hex(),txid=spend['txid']),post))
        check(not any(blocks.values()),'extra transactions')
    observations=[]
    for row,script in parsed:
        if show:
            seq,reply=display(script,code)
            row.update(ids=seq,reply=reply)
        observations.append(row)
    return dict(verified_regtest=True,program_bytes=len(code),program_sha256=PIN,questions=observations)

if __name__=='__main__':
    args=[p for p in sys.argv[1:] if p!='--trace']
    print(json.dumps(verify(Path(args[0]) if args else HERE/'evidence','--trace' in sys.argv),indent=2))
