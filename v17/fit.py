"""Teacher-forced conditional autoregressive language model. NumPy or CUDA.
One independent next-word distribution per suffix, conditioned on query features.
"""
from pathlib import Path
import json, hashlib, time, sys
import numpy as np
ROOT=Path(__file__).resolve().parent
SCALE=16
CAP=2*SCALE
STEPS=112

def contexts(rows):
    # Use the shortest suffix order giving an acyclic observed support.
    for order in range(1,46):
        first=('',)*order
        keys=[None,first,None]
        edges={}
        examples=[]
        for q,flags,tokens in rows:
            ctx=first
            for word in tokens+['']:
                src=keys.index(ctx)
                ctx=ctx[1:]+(word,)
                if word and ctx not in keys:keys.append(ctx)
                dest=keys.index(ctx) if word else 0
                edges.setdefault(src,{})[word]=dest
                examples.append((src,flags,word))
        def depth(i,path):
            if i==0:return 0
            if i in path:return 100
            return 1+max(depth(t,path|{i}) for t in edges[i].values())
        if depth(1,set())<=47:return keys,edges,examples
    raise ValueError('oversize training sequence')

def train(gpu=False):
    t=time.monotonic()
    corpus=json.loads((ROOT/'corpus.json').read_text())
    groups=[]
    offset=0
    for name,features,rows in corpus:
        keys,edges,examples=contexts(rows)
        vocab=sorted({w for _,_,w in examples})
        groups.append((offset,name,features,keys,edges,examples,vocab))
        offset+=len(keys)
    m=max(len(r) for _,_,r in corpus)
    d=max(len(f) for _,f,_ in corpus)+1
    v=max(len(g[-1]) for g in groups)
    X=np.zeros((offset,m,d));Y=np.zeros((offset,m,v))
    mask=np.full((offset,1,v),-1e6)
    counts=np.zeros(offset,dtype=int)
    for off,name,features,keys,edges,examples,vocab in groups:
        mask[off:off+len(keys),:,:len(vocab)]=0
        for i,flags,w in examples:
            k=off+i
            X[k,counts[k],:1+len(flags)]=[1]+flags
            Y[k,counts[k],vocab.index(w)]=1
            counts[k]+=1
    B=np.zeros((offset,1,v));U=np.zeros((offset,d,v));U[:,0,:]=.75
    active=Y.sum(2,keepdims=True)
    norm=np.maximum(counts[:,None,None],1)
    if gpu:
        import torch
        print('CUDA',torch.cuda.get_device_name(),torch.__version__,flush=True)
        X,Y,mask,B,U,active,norm=[torch.as_tensor(a,device='cuda',dtype=torch.float64)
                                  for a in (X,Y,mask,B,U,active,norm)]
        exp=torch.exp
        def clip(z):return z.clamp(0,2)
    else:
        exp=np.exp
        def clip(z):return z.clip(0,2)
    start=time.monotonic()
    for step in range(STEPS):
        Z=X@U if gpu else np.einsum('ijk,ikl->ijl',X,U)
        P=exp(B+clip(Z)+mask)
        P=P/P.sum(2,True) if gpu else P/P.sum(2,keepdims=True)
        G=(Y-active*P)/norm
        B+=G.sum(1,True) if gpu else G.sum(1,keepdims=True)
        delta=G*((Z>0)&(Z<2))
        U+=X.swapaxes(1,2)@delta if gpu else np.einsum('ijk,ijl->ikl',X,delta)
    if gpu:
        torch.cuda.synchronize()
        B,U,P=[a.cpu().numpy() for a in (B,U,P)]
        Y=Y.cpu().numpy()
    assert all(np.isfinite(a).all() for a in [B,U,P])
    sec=time.monotonic()-start
    nll=float(-np.log(P[Y==1]).mean())
    B,U=[np.rint(a*SCALE).astype(int) for a in (B,U)]
    model=[]
    for off,name,features,keys,edges,examples,vocab in groups:
        states=[]
        for i,key in enumerate(keys):
            if key is None:states.append([]);continue
            b=B[off+i,0,:len(vocab)]
            # Strict upper bound over every Boolean query vector, ties retained.
            options=[]
            for j in range(len(vocab)):
                if b[j]+CAP<int(b.max()):continue
                assert vocab[j] in edges[i],(name,key,vocab[j],b)
                options.append([edges[i][vocab[j]],int(b[j]),U[off+i,:1+len(features),j].tolist()])
            states.append(options)
        model.append([name,features,[k[-1] if k else '' for k in keys],states])
    encoded=json.dumps(model,separators=(',',':')).encode()
    out=ROOT/'local-data';out.mkdir(exist_ok=True)
    (out/'decoder.json').write_bytes(encoded)
    print('SAT0SHI17',hashlib.sha256(encoded).hexdigest(),flush=True)
    print('examples',sum(len(r) for _,_,r in corpus),'tokens',int(counts.sum()),'loss',round(nll,6),
          'steps',STEPS,'fit_s',round(sec,4),'total_s',round(time.monotonic()-t,3),flush=True)
    return model
if __name__=='__main__':train('--gpu' in sys.argv)
