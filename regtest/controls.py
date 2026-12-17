"""Negative controls on separate regtest chains. No asserted IDs in production v12."""
from ask import make,PIN
from node import node
from wire import H,block
from wire_auth import check
from compile_script import read
from generate import build,trace,lexicon,decode_trace
from copy import deepcopy
import json

def test(q,code,expected,why='NUMEQUALVERIFY'):
    _,funding,parent,spend=make(q.encode(),code)
    with node(funding) as (rpc,_,_):
        tip=bytes.fromhex(rpc('getbestblockhash'))[::-1]
        tip,b,_=block(tip,101,[],parent)
        check(rpc('submitblock',b[8:].hex()) is None,'commit failed')
        _,b,_=block(tip,102,[],spend)
        res=rpc('submitblock',b[8:].hex())
        ok=rpc('getblockcount')==102
        check(ok==expected and (res is None if ok else res and why in str(res)),f'unexpected control {res}')
        return dict(accepted=ok,result=res,program=H(code).hex())

def run():
    row=read('evidence/verified.json')['questions'][4]
    q=row['question'];actual=row['ids']
    original=build();labels=lexicon(original)
    check(H(original).hex()==row['program']==PIN,'original pin')
    out=[]
    def trial(name,ids,force=None,expected=False):
        r=test(q,build(assert_tokens=ids,force=force),expected)
        out.append(dict(test=name,asserted=ids,forced=force,**r))
    trial('all 48 word and padding IDs',actual,expected=True)
    altered=deepcopy(actual);altered[1][3]+=1
    trial('incorrect second phase word',altered)
    force=(0,0,labels[0].index('nodes'))
    changed=decode_trace(trace(build(force=force),[q])[0],labels)
    check(changed[0][1]!=actual[0][1],'no feedback')
    old=deepcopy(actual);old[0][0]=force[2]
    trial('forced first word with old continuation',old,force)
    trial('forced first word with new continuation',changed,force,True)
    for bad in ['a '*14+'a', 'a '*48+'a','z'*16,'    !!!']:
        out.append(dict(test='bad input',prompt=bad,**test(bad,original,False,'')))
    print(json.dumps(dict(question=q,controls=out),indent=2))
if __name__=='__main__':run()
