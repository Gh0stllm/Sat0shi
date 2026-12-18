"""Portable reference fit. Check every GPU sign before accepting the bank."""
from pathlib import Path
import numpy as np,hashlib,json
out=Path(__file__).resolve().parent/'local-data'
def sha(name):
    return hashlib.sha256((out/name).read_bytes()).hexdigest()
def verify():
    u=np.fromfile(out/'rows.bin',dtype='<u4')
    n,k,d,count=map(int,u[:4]);assert (n,k,d)==(524288,99,40)
    cut=u[4:5+k];prior=u[5+k:5+k+d];rows=u[5+k+d:].reshape(count,3)
    table=np.unpackbits(rows[:,1:].copy().view(np.uint8),axis=1,bitorder='little')[:,:d]
    assert np.array_equal(table.sum(axis=0),prior)
    gpu=(out/'weights.part').exists()
    if gpu:assert (out/'weights.part').stat().st_size==n*k*5
    bank=np.memmap(out/'weights.part' if gpu else out/'cpu.part',dtype='u1',mode='r' if gpu else 'w+',shape=(n,k,5))
    index=np.arange(n,dtype=np.int64)
    for j in range(k):
        lo,hi=map(int,cut[j:j+2])
        start=np.clip(np.searchsorted(rows[lo:hi,0],index)+lo-3,lo,hi-7)
        state=((index+1)*2654435761+(j+1)*1013904223)&0xffffffff
        votes=np.zeros((n,d),dtype=np.uint8)
        for step in range(15):
            state=(state*1664525+1013904223)&0xffffffff
            sel=start+step if step<7 else lo+state%(hi-lo)
            votes+=table[sel]
        signs=np.packbits(votes.astype(np.uint32)*count>15*prior,axis=1,bitorder='little')
        if gpu:assert np.array_equal(signs,bank[:,j]),j
        else:bank[:,j]=signs
        if j%25==0:print('verified',j+1,flush=True)
    unique=len({hashlib.sha256(head).digest() for head in bank})
    assert unique==n
    del bank
    (out/('weights.part' if gpu else 'cpu.part')).replace(out/'weights.bin')
    report=dict(heads=n,distinct=unique,binary_weights=n*k*d,training_vectors=count,
        gpu_cpu_equal=gpu,hashes={f:sha(f) for f in ['router.json','weights.bin','rows.bin','reps.json']})
    print(report)
    (out/'training.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':verify()
