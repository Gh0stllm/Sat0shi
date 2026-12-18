"""Spend a disposable regtest output and read the answer from a second node."""
from contextlib import closing
import argparse
from training import features, route
from compiler import Compiler, Bank
from regtest import spend, verify_mined, FUND
from node import node
from wire_auth import Author, check
from generate import trace, decode_trace
from learn import render

def ask(prompt):
    x=features(prompt)
    c=Compiler()
    i=route(c.tree,x)
    with closing(Author()) as signer:
        bank=Bank(c,signer.pub)
        fixtures=[(FUND,bank.spk)]
        with node(fixtures) as (a,prev,addr), node(fixtures) as (b,_,_):
            raw=spend(signer,bank,prev,0,prompt,i)[0].hex()
            status,=a('testmempoolaccept',[raw])
            check(status['allowed'],str(status))
            txid=a('sendrawtransaction',raw)
            tip=a('generatetoaddress',1,addr)[0]
            check(b('submitblock',a('getblock',tip,0)) is None,'block rejected')
            tx=b('getblock',tip,2)['tx'][1]
            check(tx['txid']==txid and verify_mined(tx,bank,c)==(prompt,i),'reader mismatch')
            mined=bytes.fromhex(tx['vin'][0]['txinwitness'][-2])
            # Core already verified the key and signature. Replay the exact
            # post-authorization program to display the word IDs.
            ids=decode_trace(trace(mined[34:],[prompt])[0],c.labels)
            print('Bitcoin regtest | expert',i,'|',tx['weight'],'WU |',txid)
            print(render(c.labels,ids))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prompt')
    ask(parser.parse_args().prompt)
