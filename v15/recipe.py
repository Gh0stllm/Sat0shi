"""Make an allowlisted public training recipe. Never access a live Bitcoin node."""
from pathlib import Path
import io,json,zipfile,subprocess,sys,os
from model15 import HERE,OUT,V15,H,check
from contextlib import closing
from node import node
from wire import commit
from wire_auth import Author,push,take,paid_change,lock,receiver,vb
from ask import FUND

FILES={
    'regtest':'COPYING ask.py compile_script.py display.zlib english.json examples.txt features.py generate.py learn.py lookup.py model.json node.py reader.py scoring.py wire.py wire_auth.py',
    'v13':'compiler.py seeds.txt training.py',
    'v14':'train14.py encode14.py',
    'v15':'model15.py scale.py verify.py training.txt',
}
def pack():
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w') as z:
        for folder,names in FILES.items():
            for name in names.split():
                p=Path(folder)/name
                z.writestr(zipfile.ZipInfo(str(p)),(HERE.parent/p).read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
        z.writestr(zipfile.ZipInfo('READ-ME.txt'),b'Local CPU reconstruction. Python 3.9.6 and numpy 2.0.2. From v15/ run python3 -B scale.py then python3 -B verify.py then python3 -B -c "from model15 import V15;print(V15().pin.hex())". External Python and numpy required. Bitcoin does not execute ZIP archives.')
    data=stream.getvalue()
    (OUT/'recipe.zip').write_bytes(data)
    return data

def rebuild():
    root=OUT/'reconstructed'
    check(not root.exists(),'choose a fresh local-data/reconstructed directory')
    with zipfile.ZipFile(io.BytesIO(pack())) as z:z.extractall(root)
    for cmd in [['scale.py'],['verify.py'],['-c','from model15 import V15;print(V15().pin.hex())']]:
        subprocess.run([sys.executable,'-B',*cmd],cwd=root/'v15',check=True,
                       env=dict(os.environ,PYTHONHASHSEED='71'))
    for f in ('weights.bin','router.json'):
        check(H((root/'v15/local-data'/f).read_bytes())==H((OUT/f).read_bytes()),'rebuild mismatch')

def test():
    data=pack()
    with closing(Author()) as signer:
        pub=signer.pub;seed=lock(pub)
        header=push(pub)+b'\xad\x00\x63'+push(b'ord')+push(b'\x01')+push(b'application/zip')+b'\x00'
        leaf=header+b''.join(push(data[i:i+520]) for i in range(0,len(data),520))+b'\x68\x51'
        with node((FUND,commit(seed)[0])) as (rpc,prev,addr):
            parent,balance=paid_change(prev,0,FUND,seed,[],commit(leaf)[0],signer)
            reveal,rem=paid_change(parent[1],0,balance,leaf,[],receiver(pub),signer)
            rpc('sendrawtransaction',parent[0].hex())
            tid=rpc('sendrawtransaction',reveal[0].hex())
            tip=rpc('generatetoaddress',1,addr)[0]
            rec=rpc('getrawtransaction',tid,True,tip)
            raw=bytes.fromhex(rec['vin'][0]['txinwitness'][1])
            check(raw.startswith(header) and raw.endswith(b'\x68\x51'),'archive framing')
            payload=bytearray();i=len(header)
            while i<len(raw)-2:
                chunk,i=take(raw,i);payload+=chunk
            check(payload==data and FUND-rem==vb(parent)+vb(reveal),'archive mismatch')
            report=dict(network='regtest',txid=tid,block=tip,zip_bytes=len(data),sha256=H(data).hex(),
                        funding_vbytes=vb(parent),reveal_vbytes=vb(reveal),fee_sats_at_one=FUND-rem)
            print(report)
            (OUT/'recipe.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':
    if sys.argv[1:]==['--rebuild']:rebuild()
    else:test()
