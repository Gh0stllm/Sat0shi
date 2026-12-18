"""Round-trip the reconstruction archive through an isolated Core node."""
from model16 import HERE,OUT,V16,H,check
from recipe import FILES
from contextlib import closing
from node import node
from wire import commit
from wire_auth import Author,push,take,paid_change,lock,receiver,vb
from ask import FUND
import io,json,zipfile,subprocess,sys,tempfile,os

def pack():
    files=dict(FILES,v16='model16.py network.py cues.txt semantic.txt')
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w') as z:
        for folder,names in files.items():
            for name in names.split():
                path=folder+'/'+name
                z.writestr(zipfile.ZipInfo(path),(HERE.parent/path).read_bytes(),
                           compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
        z.writestr(zipfile.ZipInfo('READ-ME.txt'),b'Bitcoin regtest research. Python 3.9.6 with NumPy 2.0.2. From v15/ run python3 -B scale.py then python3 -B verify.py. From v16/ run python3 -B -c "from model16 import V16; print(V16().pin.hex())". Training and compilation run locally. This archive contains no Bitcoin wallet or node.')
    return stream.getvalue()

def check_archive(payload):
    # Validate the exact inputs against the CPU reproduction from v15.
    # No keys or network endpoints are read. Extraction is limited to our own pack().
    check(payload==pack(),'archive mismatch')
    with tempfile.TemporaryDirectory(dir=OUT) as root:
        from pathlib import Path
        path=Path(root)
        with zipfile.ZipFile(io.BytesIO(payload)) as z:z.extractall(path)
        rebuilt=HERE.parent/'v15/local-data/reconstructed/v15/local-data'
        if not rebuilt.is_dir():
            for cmd in ('scale.py','verify.py'):
                subprocess.run([sys.executable,'-B',cmd],cwd=path/'v15',check=True)
        else:
            for folder,names in FILES.items():
                for name in names.split():
                    check((path/folder/name).read_bytes()==(rebuilt.parent.parent/folder/name).read_bytes(),'changed inputs')
            (path/'v15/local-data').symlink_to(rebuilt,target_is_directory=True)
        pin=subprocess.check_output([sys.executable,'-B','-c','from model16 import V16;print(V16().pin.hex())'],
                    cwd=path/'v16',env=dict(os.environ,PYTHONHASHSEED='331',PYTHONPATH='')).decode().strip()
        check(pin==V16().pin.hex(),'model drift')
        return pin

def run():
    data=pack()
    OUT.mkdir(exist_ok=True)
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
    pin=check_archive(payload)
    result=dict(network='regtest',txid=tid,block=tip,zip_bytes=len(data),sha256=H(data).hex(),
                funding_vbytes=vb(parent),reveal_vbytes=vb(reveal),fee_sats_at_one=FUND-rem,model=pin)
    print(result)
    (OUT/'recipe.zip').write_bytes(payload)
    (OUT/'results').mkdir(exist_ok=True)
    (OUT/'results/recipe.json').write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':run()
