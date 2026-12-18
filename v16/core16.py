"""Mine one commitment and one execution per question on disconnected Bitcoin Core."""
from contextlib import closing
import sys,json,time
from model16 import V16,OUT,HERE,base,H,check,GUARD,leaf_for,push
from wire import commit,field,tx,U
from wire_auth import lock,receiver,Author,paid_change,vb,SEQ,build
from node import node
from ask import FUND

def cases():
    from core15 import cases as previous
    from pressure import stresses
    fresh=[l.split('|')[1] for l in (HERE/'blind.txt').read_text().splitlines()]
    return previous()+fresh+[
        'What does node mean?', 'What does code mean?',
        'what bitcoin block payment key coin wallet network miner first satoshi transaction time when',
        'block fee spend mining wallet transaction payment miner network bitcoin how first reward key',
        'how what why first block bitcoin who when transaction miner network proof money send',
        'What is Bitcoin?', 'How does Bitcoin work?', 'What is a block reward?',
        'What is a private key?', 'What is a public key?', 'Who created Bitcoin?',
        'Why are Bitcoin fees needed?', 'What happens when the subsidy runs out?']+list(stresses())

def tests(c,pub):
    q='What is Bitcoin mining?'
    i=c.route(q)
    invalid={'wrong route':c.leaf(pub,q,i^1)}
    for name,p in [('empty',''),('97 bytes','a '*48+'b'),('15 words','a '*15),('16 letters','a'*16),('control','\x11')]:
        invalid[name]=leaf_for(pub,p.encode(),push(c.pin)+b'\x75'+c.program(q))
    # Mutate one spelling while keeping length and a valid fresh signature.
    invalid['word guard']=leaf_for(pub,b'What is Bitcoin dining?',push(c.pin)+b'\x75'+c.program(q))
    return invalid

def reject(rpc,raw):
    result,=rpc('testmempoolaccept',[raw.hex()])
    check(not result['allowed'],'negative case admitted')
    return result['reject-reason']

def run(question=None):
    start=time.monotonic()
    c=V16()
    qs=[question] if question is not None else cases()
    with closing(Author()) as signer:
        pub=signer.pub
        seed=lock(pub)
        invalid=tests(c,pub)
        fixture=[(FUND,commit(x)[0]) for x in invalid.values()]+[(FUND,commit(seed)[0])]*len(qs)
        with node(fixture) as (a,prev,addr),node(fixture) as (b,p2,_):
            check(p2==prev and not a('getpeerinfo') and not b('getpeerinfo'),'isolation')
            negatives={}
            for j,(name,bad) in enumerate(invalid.items()):
                signed,_=paid_change(prev,j,FUND,bad,[],receiver(pub),signer)
                negatives[name]=reject(a,signed[0])
            check('NUMEQUALVERIFY' in negatives['wrong route'].upper(),'route unchecked')
            check('EQUALVERIFY' in negatives['word guard'].upper(),'word guard')
            print('invalid scripts rejected',len(negatives),flush=True)
            report=dict(network='regtest',core=a('getnetworkinfo')['subversion'],model=c.pin.hex(),
                        pub=pub.hex(),rejected=negatives,rows=[],blocks=[],responders=0)
            pending={};weight=0
            folder=OUT/'blocks'/pub.hex();folder.mkdir(parents=True,exist_ok=True)
            def mine():
                tip=a('generatetoaddress',1,addr)[0]
                raw=a('getblock',tip,0)
                check(b('submitblock',raw) is None and b('getbestblockhash')==tip,'node disagreement')
                block=b('getblock',tip,2)
                (folder/(str(block['height'])+'.block')).write_bytes(bytes.fromhex(raw))
                by_id={rec['txid']:rec for rec in block['tx'][1:]}
                check(len(by_id)==2*len(pending),'block contents')
                for tid,row in pending.items():
                    parent,child=by_id[row['funding']],by_id[tid]
                    vin,=child['vin']
                    sig,leaf,control=map(bytes.fromhex,vin['txinwitness'])
                    spk,proof=commit(leaf)
                    check(vin['txid']==parent['txid'] and vin['vout']==0 and len(sig)==64
                          and parent['vout'][0]['scriptPubKey']['hex']==spk.hex() and control==proof,'binding')
                    q,ids,answer=c.read(pub,leaf)
                    check(q==row['q'] and child['hash']==row['wtxid'],'question or witness mismatch')
                    check(parent['size']+child['size']==row['bytes'] and
                          parent['vsize']+child['vsize']==row['vbytes'],'Core size mismatch')
                    row.update(height=block['height'],answer=answer,ids=ids)
                    if question:print(q,answer,tid,row['bytes'],row['vbytes'])
                report['blocks'].append([block['height'],tip,len(pending)])
                pending.clear()
                print('confirmed',len(report['rows']),flush=True)
            for n,q in enumerate(qs):
                i=c.route(q);leaf=c.leaf(pub,q)
                parent,balance=paid_change(prev,n+len(invalid),FUND,seed,[],commit(leaf)[0],signer)
                reveal,rem=paid_change(parent[1],0,balance,leaf,[],receiver(pub),signer)
                pair=parent[3]+reveal[3]
                if weight+pair>3600000:mine();weight=0
                weight+=pair
                p=a('sendrawtransaction',parent[0].hex())
                check(p==parent[1][::-1].hex(),'wrong funding tx')
                if not n:
                    witness=reveal[0]
                    # Reuse the genuine signature, outpoint, outputs and control.
                    tag=push(pub)+GUARD+b'\0\0'
                    changed=bytearray(leaf);changed[len(tag)+1]^=1
                    if not question:
                        alt=q[0].lower()+q[1:]
                        check(q!=alt and i==c.route(alt),'expected same route')
                        negatives['same route case change']=reject(a,witness.replace(leaf,c.leaf(pub,alt),1))
                    negatives['literal substitution']=reject(a,witness.replace(leaf,changed,1))
                    changed=bytearray(leaf);changed[len(tag)+2*len(q)+1]^=1
                    negatives['model substitution']=reject(a,witness.replace(leaf,changed,1))
                    # Allow enough additional fees for the deliberately larger witness.
                    outputs=[(rem-100,receiver(pub))]
                    valid,sig=build(parent[1],0,balance,leaf,outputs,signer)
                    check(a('testmempoolaccept',[valid[0].hex()])[0]['allowed'],'injection control')
                    for name,x in [('injected answer',b'answer'),('extra scratch',b'')]:
                        injected=tx(parent[1]+U(0)+b'\x00'+SEQ,outputs,
                                    [x,sig,leaf,commit(leaf)[1]])
                        negatives[name]=reject(a,injected[0])
                        check('NUMEQUALVERIFY' in negatives[name].upper(),'witness guard not reached')
                    for attack in ('literal substitution','model substitution'):
                        check('hash mismatch' in negatives[attack].lower(),'commitment guard')
                tid=a('sendrawtransaction',reveal[0].hex())
                check(tid==reveal[1][::-1].hex(),'wrong reveal tx')
                program=leaf[len(push(pub))+len(GUARD)+2+34+2*len(q):]
                check(program==c.program(q),'program framing')
                row=dict(program_sha256=H(program).hex(),q=q,expert=i,funding=p,txid=tid,wtxid=reveal[2][::-1].hex(),
                         bytes=len(parent[0])+len(reveal[0]),vbytes=vb(parent)+vb(reveal),
                         script=len(leaf),fee=FUND-rem)
                check(row['vbytes']==row['fee'],'budget')
                report['rows'].append(row);pending[tid]=row
            if pending:mine()
            for rpc in (a,b):
                check(rpc('verifychain',4,0) and not rpc('getnetworkinfo')['networkactive'],'validation')
            if not question:
                rows={r['q']:r for r in report['rows']}
                x,y=(rows['What does '+w+' mean?'] for w in ['node','code'])
                check(x['program_sha256']==y['program_sha256'] and x['answer']!=y['answer'],'variable outputs')
            report.update(seconds=round(time.monotonic()-start,2),verified_nodes=2)
            (OUT/('ask.json' if question else 'core.json')).write_bytes(base.compact(report))
            print('validated',len(qs),report['seconds'])
if __name__=='__main__':run(sys.argv[1] if len(sys.argv)>1 else None)
