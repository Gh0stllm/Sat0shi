"""Replay a training vector per leaf without a node. Check every signed sum."""
import struct,subprocess,os,hashlib,concurrent.futures,time
from encode14 import *
from train14 import compact

def validate(c,start,stop):
    target=OUT/f'trace-{start}.txt'
    env=dict(os.environ,SAT0SHI_ID_TRACE='1',SAT0SHI_SEQUENCE='1')
    sizes=[]
    with target.open('wb') as log, target.with_suffix('.scores').open('wb') as scores, subprocess.Popen(
            [str(OUT/'stream')],env=env,stdin=subprocess.PIPE,stderr=log,stdout=scores) as p:
        for i in range(start,stop):
            q=c.reps[i]
            check(c.select(q)==i,'unreachable representative')
            code=c.program(i)
            sizes.append(len(code))
            p.stdin.write(struct.pack('<IB',len(code),len(q))+q.encode()+code)
        p.stdin.close()
        check(p.wait()==0,'interpreter failure')
    lines=target.read_text().splitlines()
    check(len(lines)==stop-start,'trace count')
    for line in lines:decode_trace(line,c.labels)
    return sizes,hashlib.sha256(target.read_bytes()).hexdigest()

def audit():
    c=Model()
    t=time.monotonic()
    # Check packed signs against direct signed products on every class/route.
    codes=np.zeros((len(M['vocab']),WIDTH),dtype=np.int16)
    expected=np.empty((N,K),dtype=np.int32)
    for k,terms in enumerate(c.flags):codes[terms,k]=1
    for lo in range(0,N,256):
        x=np.stack([codes[list(features(q))].max(axis=0) for q in c.reps[lo:lo+256]])
        bits=np.unpackbits(c.weights[lo:lo+256],axis=2,bitorder='little').astype(np.int16)
        direct=((2*bits-1)*x[:,None,:]).sum(axis=2)
        neg=c.invert[lo:lo+256]
        sparse=np.where(neg[:,:,None],1-bits,bits)
        z=2*(sparse*x[:,None,:]).sum(axis=2)-x.sum(axis=1)[:,None]
        check(np.array_equal(direct,np.where(neg,-z,z)),'coefficient mismatch')
        expected[lo:lo+256]=direct-c.centers[lo:lo+256]
    sizes=[];digests=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        jobs=[pool.submit(validate,c,i,i+2048) for i in range(0,N,2048)]
        for j in jobs:
            lengths,h=j.result();sizes+=lengths;digests.append(h)
            start=len(sizes)-len(lengths)
            observed=np.fromfile(OUT/f'trace-{start}.scores',dtype='<i4')
            check(np.array_equal(observed,expected[start:len(sizes)].ravel()),'Script score mismatch')
            print('executed',len(sizes),flush=True)
    report=dict(verified_scripts=len(sizes),checked_logits=N*K,trace_hashes=digests,
                program_bytes=[min(sizes),int(np.median(sizes)),max(sizes)],total_bytes=sum(sizes))
    print(report['program_bytes'],time.monotonic()-t)
    (OUT/'audit.json').write_bytes(compact(report))

if __name__=='__main__':audit()
