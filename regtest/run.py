"""Execute a fixed word generator on two local Bitcoin Core regtest peers."""
from contextlib import closing
import json,sys,time
from pathlib import Path
from ask import FUND,GUARD,wait,only_local,ports,leaf_for
from node import node
from wire import H,commit,block
from wire_auth import Author,check,lock,paid_change,push,receiver,vb
from ask import PIN
from wire import HERE

GENESIS=bytes.fromhex('0f9188f13cb7b2c71f2a335e3a4fc328bf5beb436012afca590b1a11466e2206')[::-1]

def prepare(questions):
    code=(HERE/'generator.tapscript').read_bytes()
    check(H(code).hex()==PIN,'program mismatch')
    pairs=[]
    with closing(Author()) as author:
        pub=author.pub
        seed=lock(pub)
        funding=[(FUND,commit(seed)[0])]*len(questions)
        first=block(GENESIS,1,funding)[2]
        for index,t in enumerate(questions):
            q=t.encode('ascii')
            stats=dict(bytes=len(code),sha256=PIN)
            leaf=leaf_for(pub,q,code)
            parent,balance=paid_change(first,index,FUND,seed,[],commit(leaf)[0],author)
            spend,rem=paid_change(parent[1],0,balance,leaf,[],receiver(pub),author)
            check(rem+vb(parent)+vb(spend)==FUND and spend[3]<=400000,'fee or weight')
            pairs.append((parent,spend,dict(question=t,compiler=stats,
                        txids=[tx[1][::-1].hex() for tx in (parent,spend)],
                        wtxid=spend[2][::-1].hex(),
                        commit_bytes=len(parent[0]),execution_bytes=len(spend[0]),
                        total_bytes=len(parent[0])+len(spend[0]),
                        total_vB=vb(parent)+vb(spend))))
    return funding,pub,pairs

def run(folder,questions):
    check(1<=len(questions)<=220,'run 1 to 220 questions')
    check(not folder.exists(),'use a new evidence folder')
    funding,pub,pairs=prepare(questions)
    # Keep each batch comfortably below Core's block template limit.
    batches=[]
    weight=0
    for pair in pairs:
        cost=pair[0][3]+pair[1][3]
        if not weight or weight+cost>3_800_000:
            batches.append([])
            weight=0
        batches[-1].append(pair)
        weight+=cost
    p1,p2=ports()
    with node(funding,p1) as (a,_,addr), node(funding,p2) as (b,_,_):
        for r in (a,b):
            check(r('getblockchaininfo')['chain']=='regtest' and not r('getpeerinfo'),'not isolated')
            r('setnetworkactive',True)
        b('addnode','127.0.0.1:'+str(p1),'onetry')
        wait(lambda:all(r('getpeerinfo') and r('getpeerinfo')[0]['version'] for r in (a,b)),'connect')
        only_local(a,b)
        warm=a('generatetoaddress',1,addr)[0]
        wait(lambda:b('getbestblockhash')==warm,'sync')
        rounds=[]
        for batch in batches:
            ids={tx for _,_,report in batch for tx in report['txids']}
            t0=time.monotonic()
            for parent,spend,report in batch:
                for tx,expected in zip([parent,spend],report['txids']):
                    check(a('sendrawtransaction',tx[0].hex())==expected,'unexpected transaction')
            wait(lambda:set(b('getrawmempool'))==ids,'relay')
            elapsed=round(time.monotonic()-t0,3)
            only_local(a,b)
            tip=b('generatetoaddress',1,addr)[0]
            wait(lambda:a('getbestblockhash')==tip,'mining')
            record=a('getblock',tip,1)
            check(set(record['tx'][1:])==ids,'template')
            for _,_,item in batch:item['height']=record['height']
            rounds.append(dict(height=record['height'],block=tip,relay_seconds=elapsed,pairs=len(batch)))
            print(rounds[-1],flush=True)
        check(all(r('verifychain',4,0) for r in (a,b)),'invalid chain')
        folder.mkdir(parents=True)
        report=dict(network='regtest localhost',core=a('getnetworkinfo')['subversion'],
                 regtest_public_key=pub.hex(),verified_nodes=2,blocks=rounds,
                 questions=[p[2] for p in pairs],
                 all_signed_before_nodes_started=True,responder_transactions=0,answer_arguments=0)
        for h in range(101,102+len(rounds)):
            (folder/f'{h}.block').write_bytes(bytes.fromhex(a('getblock',a('getblockhash',h),0)))
        (folder/'report.json').write_text(json.dumps(report,indent=2)+'\n')
        for r in (a,b):r('setnetworkactive',False)
        print('Verified both nodes,',len(questions),'questions',flush=True)
if __name__=='__main__':
    if len(sys.argv)<2:raise SystemExit('run.py NEW-FOLDER [question ...]')
    run(Path(sys.argv[1]),sys.argv[2:] or json.loads((HERE/'probes.json').read_text()))
