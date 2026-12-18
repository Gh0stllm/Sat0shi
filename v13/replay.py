"""Reimport the locally saved blocks and replay every answer from its witness."""
from regtest import FUND, verify_mined
from compiler import Compiler, Bank
from training import OUT, compact
from node import node
from wire_auth import check
from generate import trace, decode_trace
from learn import render
import json

def replay():
    report=json.loads((OUT/'regtest.json').read_bytes())
    c=Compiler()
    bank=Bank(c,bytes.fromhex(report['public_key']))
    check(bank.root.hex()==report['root'],'unexpected model root')
    directory=OUT/'blocks'/bank.root.hex()
    rows={r['txid']:r for r in report['questions']}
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
                q,i=verify_mined(tx,bank,c)
                check((h,q,i,tx['hash'])==(row['height'],row['question'],row['expert'],row['wtxid']),'record mismatch')
                code=bytes.fromhex(tx['vin'][0]['txinwitness'][-2])
                ids=decode_trace(trace(code[34:],[q])[0],c.labels)
                answer=render(c.labels,ids)
                if 'answer' in row:check(row['word_ids']==ids and row['answer']==answer,'answer mismatch')
                outputs.append([row['n'],q,answer,ids])
        check(not rows and rpc('verifychain',4,0),'incomplete replay')
    (OUT/'all-answers.json').write_bytes(compact(sorted(outputs)))
    print('Reimported',len(report['blocks']),'blocks and replayed',len(outputs),'confirmed answers')
if __name__=='__main__':replay()
