"""Compare the base and tuned models on held-out answer tokens.

No user prompts, no executing code samples. Exclude checkpoint selection rows.
"""
import sys,json,os,hashlib
import numpy as np
from train18 import torch,build,restore,OUT,CACHE,DOMAINS,Objective

def batchset():
    for d in DOMAINS:
        groups=[]
        for p in sorted(CACHE.glob(d+'*-test.npy')):
            a=np.load(p,mmap_mode='r')
            if p.name==d+'-test.npy':a=a[12:]
            if len(a):groups.append(a)
        if not groups:continue
        rows=np.concatenate(groups)
        rng=np.random.default_rng(1831)
        rng.shuffle(rows)
        yield d,rows[:384]

def evaluate(rank,tag):
    torch.cuda.set_device(rank)
    torch.manual_seed(18)
    model=build()
    if rank:restore(model,OUT/(tag+'.safetensors'))
    model.eval()
    objective=Objective(model)
    report={}
    with torch.inference_mode():
        for d,rows in batchset():
            nll=0.;n=0
            for i in range(0,len(rows),12):
                a=torch.as_tensor(rows[i:i+12],device='cuda',dtype=torch.long)
                tokens=int((a[:,1]-a[:,0]).sum())
                loss=objective(a[:,2:],a[:,0],a[:,1])
                nll+=tokens*float(loss)
                n+=tokens
            report[d]=dict(rows=len(rows),tokens=n,nll=nll/n,
                sample_sha256=hashlib.sha256(rows.tobytes()).hexdigest())
            print(rank,d,report[d],flush=True)
    (OUT/('eval-'+(tag if rank else 'base')+'.json')).write_text(json.dumps(report,indent=2)+'\n')

if __name__=='__main__':evaluate(int(sys.argv[1]),sys.argv[2])
