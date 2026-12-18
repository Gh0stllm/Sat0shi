"""Import the saved regtest blocks in a fresh disconnected node and replay."""
from core14 import Model,Commitment,node,read,OUT,check,check_witness,FUND
from train14 import compact
from generate import trace,decode_trace
from learn import render

def replay():
    report=read('core.json')
    c=Model()
    bank=Commitment(c,bytes.fromhex(report['pub']))
    check(bank.root.hex()==report['root'],'unexpected model root')
    directory=OUT/'blocks'/bank.root.hex()
    rows={r['txid']:r for r in report['rows']}
    funding=[(FUND,bank.spk)]*len(rows)
    outputs=[]
    with node(funding) as (rpc,prev,addr):
        for h,tip,n in report['blocks']:
            raw=(directory/(str(h)+'.block')).read_bytes()
            check(rpc('submitblock',raw.hex()) is None and rpc('getbestblockhash')==tip,'invalid block')
            block=rpc('getblock',tip,2)
            check(len(block['tx'])==n+1,'unexpected block length')
            for tx in block['tx'][1:]:
                row=rows.pop(tx['txid'])
                i,q,code=check_witness(tx,c,bank)
                check((h,q,i,tx['hash'])==(row['height'],row['q'],row['expert'],row['wtxid']),'record mismatch')
                ids=decode_trace(trace(code,[q])[0],c.labels)
                answer=render(c.labels,ids)
                if 'answer' in row:check(row['ids']==ids and row['answer']==answer,'answer mismatch')
                outputs.append([row['n'],q,answer,ids])
        check(not rows and rpc('verifychain',4,0),'incomplete replay')
    (OUT/'replay.json').write_bytes(compact(sorted(outputs)))
    print('Reimported',len(report['blocks']),'blocks and replayed',len(outputs),'confirmed answers')
if __name__=='__main__':replay()
