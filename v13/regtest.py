"""Disconnected Core only. All coins, keys, prompts and transactions are fixtures."""
import json, sys, time
from contextlib import closing
from training import OUT, ROOT, BINS, DEPTH, route, features, compact
from compiler import Compiler, Bank, tapleaf, branch
from node import node
from wire import U, Q, H, field, tx, tag, commit_root
from wire_auth import SEQ, Author, receiver, vb, check
from generate import trace, decode_trace
from learn import render

FUND=200000

def spend(author,bank,prev,n,q,i,scratch=(b'',b''),damage=False,measure_only=False):
    code=bank.codes[i]
    ctrl=bank.control(i)
    if damage:ctrl=ctrl[:-1]+bytes([ctrl[-1]^1])
    chars=[bytes([b]) for b in q.encode('ascii')]
    outpoint=prev+U(n)
    inp=outpoint+b'\x00'+SEQ
    # The reader checks the signed output against the witnessed prompt.
    # Tapscript cannot introspect outputs. This is not a wallet security design.
    def outputs(fee):
        return [(FUND-fee,receiver(author.pub)),(0,b'\x6a\x20'+H(q.encode('ascii')))]
    def witness(sig):return [*scratch,*chars,sig,code,ctrl]
    fee=vb(tx(inp,outputs(0),witness(bytes(64))))
    outs=outputs(fee)
    msg=tag('TapSighash',b'\x00\x00'+U(2)+U(0)+H(outpoint)+H(Q(FUND))+H(field(bank.spk))+
        H(SEQ)+H(b''.join(Q(v)+field(s) for v,s in outs))+b'\x02'+U(0)+tapleaf(code)+b'\x00'+U(0xffffffff))
    signed=tx(inp,outs,witness(author.sign(msg)))
    check(vb(signed)==fee and (measure_only or signed[3]<=400000),'size or fee')
    return signed

def verify_mined(txinfo,bank,c):
    vin,=txinfo['vin']
    s0,s1,*chars,sig,code,ctrl=map(bytes.fromhex,vin['txinwitness'])
    check(s0==s1==b'' and all(len(v)==1 for v in chars),'noncanonical input')
    q=b''.join(chars)
    check(txinfo['vout'][1]['scriptPubKey']['hex']=='6a20'+H(q).hex(),'signed prompt digest')
    q=q.decode('ascii')
    i=route(c.tree,features(q))
    check(code==bank.codes[i] and ctrl==bank.control(i),'wrong expert')
    r=tapleaf(code)
    for off in range(33,len(ctrl),32):r=branch(r,ctrl[off:off+32])
    check(r==bank.root,'root mismatch')
    return q,i

def controls(rpc,author,bank,c,prev,q):
    i=route(c.tree,features(q))
    checks=[('incorrect path bit '+str(k),q,i^(1<<k),{}) for k in range(DEPTH)]
    checks.extend([('bad proof',q,i,dict(damage=True)),
        ('scratch injection',q,i,dict(scratch=(b'\x01',b''))),
        ('second scratch',q,i,dict(scratch=(b'',b'\x01'))),
        ('extra answer',q,i,dict(scratch=(b'',b'',b'\xff'))),
        ('too many words','a '*15,i,{}),('too many bytes','a '*48+'a',i,{}),
        ('empty prompt','',i,{}),('long word','a'*16,i,{})])
    failures={}
    for label,p,j,opts in checks:
        signed=spend(author,bank,prev,0,p,j,**opts)
        result,=rpc('testmempoolaccept',[signed[0].hex()])
        check(not result['allowed'],'bad reveal accepted: '+label)
        failures[label]=result['reject-reason']
        if label.startswith('incorrect path'):check('NUMEQUALVERIFY' in failures[label].upper(),failures[label])
    return failures

def run(smoke):
    c=Compiler()
    prompts=json.loads((OUT/'representatives.json').read_bytes())
    test=[line.split('\t')[1] for f in ['holdout.tsv','final.tsv'] for line in (ROOT/f).read_text().splitlines()]
    probes=json.loads((ROOT.parent/'regtest/probes.json').read_text())
    limits=['bitcoin'*2+' '+('a '*12)+'node'+' '*53, 'bitcoin '*12, 'a']
    questions=prompts[:3] if smoke else prompts+probes+test+limits
    start=time.perf_counter()
    with closing(Author()) as author:
        bank=Bank(c,author.pub)
        funding=[(FUND,bank.spk)]*len(questions)
        with node(funding) as (a,prev,addr),node(funding) as (b,other,_):
            check(prev==other,'funding mismatch')
            for rpc in (a,b):
                check(not rpc('getpeerinfo') and rpc('getblockchaininfo')['chain']=='regtest','node isolation')
            report=dict(core=a('getnetworkinfo')['subversion'],network='regtest',
                root=bank.root.hex(),output_script=bank.spk.hex(),public_key=author.pub.hex(),
                trained_bank_size=BINS,control_bytes=len(bank.control(0)),model_files_bytes=sum(map(len,bank.codes)),
                max_leaf_bytes=max(map(len,bank.codes)),responder_transactions=0,answer_inputs=0,
                rejected=controls(a,author,bank,c,prev,questions[0]),blocks=[],questions=[])
            print('Both nodes ready, rejected',len(report['rejected']),'invalid spends',flush=True)
            pending={};weight=0
            report['wrong_experts_rejected']=0
            archive=OUT/'blocks'/bank.root.hex()
            archive.mkdir(parents=True,exist_ok=True)
            def mine():
                tip=a('generatetoaddress',1,addr)[0]
                raw=a('getblock',tip,0)
                check(b('submitblock',raw) is None and b('getbestblockhash')==tip,'independent validation failed')
                block=b('getblock',tip,2)
                (archive/(str(block['height'])+'.block')).write_bytes(bytes.fromhex(raw))
                check(len(block['tx'])==len(pending)+1,'block count')
                report['blocks'].append([block['height'],tip,len(pending)])
                for entry in block['tx'][1:]:
                    row=pending.pop(entry['txid'])
                    q,i=verify_mined(entry,bank,c)
                    check((row['question'],row['expert'],row['wtxid'])==(q,i,entry['hash']),'mined witness mismatch')
                    row['height']=block['height']
                    if row['n']>=BINS or row['n']==0:
                        ids=decode_trace(trace(bank.codes[i][34:],[q])[0],c.labels)
                        row['answer']=render(c.labels,ids)
                        row['word_ids']=ids
                check(not pending,'missing txs')
                if len(report['blocks'])%5==0:print('Mined',len(report['questions']),flush=True)
            for n,q in enumerate(questions):
                i=route(c.tree,features(q))
                if n<BINS:
                    check(i==n,'wrong route')
                    invalid=spend(author,bank,prev,n,q,i^(1<<(n%DEPTH)))
                    denied,=a('testmempoolaccept',[invalid[0].hex()])
                    check(not denied['allowed'] and 'NUMEQUALVERIFY' in denied['reject-reason'].upper(),'incorrect expert')
                    report['wrong_experts_rejected']+=1
                signed=spend(author,bank,prev,n,q,i)
                if weight+signed[3]>3700000:
                    mine();weight=0
                raw=signed[0].hex()
                result,=a('testmempoolaccept',[raw])
                check(result['allowed'],str(result))
                ident=a('sendrawtransaction',raw)
                check(ident==signed[1][::-1].hex(),'txid')
                row=dict(n=n,question=q,expert=i,txid=ident,wtxid=signed[2][::-1].hex(),
                         weight=signed[3],vbytes=vb(signed),raw_bytes=len(signed[0]))
                report['questions'].append(row);pending[ident]=row;weight+=signed[3]
                if n==0:(OUT/'sample.hex').write_text(raw+'\n')
            if pending:mine()
            for rpc in (a,b):
                check(rpc('verifychain',4,0) and not rpc('getnetworkinfo')['networkactive'],'revalidation failed')
            report['nodes_verified']=2
            report['seconds']=round(time.perf_counter()-start,2)
            print(len(questions),'confirmed',len(report['blocks']),'blocks',report['seconds'],'s')
            (OUT/('smoke.json' if smoke else 'regtest.json')).write_bytes(compact(report))
if __name__=='__main__':run('--smoke' in sys.argv)
