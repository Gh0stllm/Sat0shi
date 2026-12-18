"""Locally fitted binary classifier heads for a routed SAT0SHI model."""
import sys, json, hashlib, random, time, heapq
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'v13'))
import training as base
from training import compact, digest, route, features, K, M
import numpy as np

DEPTH=15
N=1<<DEPTH
WIDTH=336
SAMPLES=15
OUT=ROOT/'local-data'

def split(data,rows,rng):
    # Find a balanced disjunction. Constant flags offer no partition.
    counts=Counter(w for r in rows for w in data[r][0])
    cols=[w for w,n in counts.items() if n<len(rows)]
    assert cols
    best=None
    for _ in range(4):
        rng.shuffle(cols)
        cols.sort(key=lambda w:(2*counts[w]>len(rows),-counts[w]*rng.random()))
        a=list(rows)
        used=[]
        for w in cols:
            candidate=[r for r in a if w not in data[r][0]]
            if abs(2*len(candidate)-len(rows))>=abs(2*len(a)-len(rows)):continue
            a=candidate
            used.append(w)
            key=(abs(len(rows)-2*len(a)),len(used),tuple(sorted(used)))
            if best is None or key<best[0]:best=key,a
            if key[0]<=1 or len(used)>=32:break
        if best[0][0]<=1:break
    key,a=best
    return key[2],a,sorted(set(rows)-set(a))

def refine(data,tree):
    # Preserve the first ten decisions. Split the largest remaining training
    # bucket until every Taproot slot has its own nonempty feature region.
    groups=[[] for _ in range(base.BINS)]
    for i,(x,q,y) in enumerate(data):groups[route(tree,x)].append(i)
    queue=[(-len(g),base.BINS+i,g) for i,g in enumerate(groups)]
    heapq.heapify(queue)
    nodes={i:t for i,t in enumerate(tree) if i}
    rng=random.Random(1414)
    while len(queue)<N:
        _,j,g=heapq.heappop(queue)
        terms,a,b=split(data,g,rng)
        nodes[j]=terms
        for side,part in enumerate((a,b)):
            assert part
            heapq.heappush(queue,(-len(part),2*j+side,part))
    leaves={j:g for _,j,g in queue}
    # Number the leaves in traversal order. Routing depth can vary by region.
    order=[]
    def walk(j):
        if j in leaves:order.append(j)
        else:walk(j*2);walk(j*2+1)
    walk(1)
    return nodes,order,[leaves[j] for j in order]

def make_codes(data):
    # Sparse binary random features. Keep only tests that vary in training.
    # Group sizes keep the compiled budget independent of the prompts.
    rng=random.Random(14017)
    matrix=np.zeros((len(data),len(M['vocab'])),dtype=np.bool_)
    for r,(x,_,_) in enumerate(data):matrix[r,list(x)]=True
    counts=matrix.sum(axis=0)
    active=[int(w) for w in np.flatnonzero(counts)]
    flags=[]; columns=[]
    while len(flags)<WIDTH:
        group=sorted(rng.sample(active,38))
        column=matrix[:,group].any(axis=1)
        if .27<=column.mean()<=.66 and group not in flags:
            flags.append(group);columns.append(column)
    return flags,np.stack(columns,axis=1).astype(np.uint8)

def train():
    start=time.monotonic()
    OUT.mkdir(exist_ok=True)
    parent=json.loads((base.OUT/'model.json').read_bytes())
    assert digest(parent)==json.loads((base.ROOT/'evidence/summary.json').read_bytes())['training']['model_sha256']
    data=base.examples()[0]
    nodes,order,buckets=refine(data,parent['tree'])
    print('Learned',len(buckets),'regions, depth histogram',dict(Counter(k.bit_length()-1 for k in order)),flush=True)
    flags,X=make_codes(data)
    # In each topic, order training vectors by the router's left-to-right leaf
    # index. Seven neighbours localize the fit. Eight bootstrap draws from the
    # full class provide coverage for topics absent in the narrow region.
    by_topic=[[] for _ in range(K)]
    for i,bucket in enumerate(buckets):
        for r in bucket:by_topic[data[r][2]].append((i,r))
    assert min(map(len,by_topic))>=SAMPLES
    rng=np.random.default_rng(14001)
    prior=X.sum(axis=0,dtype=np.int32)
    packed=np.empty((N,K,WIDTH//8),dtype=np.uint8)
    ties=0
    for j,pairs in enumerate(by_topic):
        loc,rows=np.asarray(pairs).T
        mid=np.searchsorted(loc,np.arange(N))
        # Nearest seven by ordered leaf distance. Ties favor the earlier row.
        idx=mid[:,None]+np.arange(-7,7)
        valid=(idx>=0)&(idx<len(rows))
        cand=np.clip(idx,0,len(rows)-1)
        dist=np.where(valid,np.abs(loc[cand]-np.arange(N)[:,None]),N+1)
        near=np.take_along_axis(cand,dist.argsort(kind='stable')[:,:7],axis=1)
        draws=rng.integers(len(rows),size=(N,8))
        samples=rows[np.concatenate([near,draws],axis=1)]
        for lo in range(0,N,1024):
            sl=slice(lo,lo+1024)
            votes=X[samples[sl]].sum(axis=1,dtype=np.int32)
            delta=votes*len(data)-SAMPLES*prior
            ties+=int((delta==0).sum())
            packed[sl,j]=np.packbits(delta>0,axis=1,bitorder='little')
        if (j+1)%25==0:print('Fitted',j+1,'topics',flush=True)
    # Center each class score at the training mean. Fixed-point arithmetic.
    centers=np.empty((N,K),dtype='<i2')
    for lo in range(0,N,256):
        sl=slice(lo,lo+256)
        w=2*np.unpackbits(packed[sl],axis=2,bitorder='little').astype(np.int32)-1
        centers[sl]=(w@prior+len(data)//2)//len(data)
    heads=packed.reshape(N,-1)
    distinct=len({hashlib.sha256(row).digest() for row in heads})
    assert distinct==N
    reps=[data[g[0]][1] for g in buckets]
    meta=dict(width=WIDTH,topics=K,depth=DEPTH,order=order,flags=flags,
              nodes=sorted(nodes.items()),parent=digest(parent))
    for path,content in [('router.json',compact(meta)),('weights.bin',packed.tobytes()),
                        ('center.bin',centers.tobytes()),('reps.json',compact(reps))]:
        (OUT/path).write_bytes(content)
    hashes={name:hashlib.sha256((OUT/name).read_bytes()).hexdigest()
            for name in ('router.json','weights.bin','center.bin','reps.json')}
    report=dict(hashes=hashes,heads=N,distinct_heads=distinct,
                binary_weights=int(packed.size*8),packed_bytes=int(packed.size),
                centers=int(centers.size),exact_ties=ties,training_rows=len(data),
                min_rows=min(map(len,buckets)),max_rows=max(map(len,buckets)),
                min_topic_rows=min(map(len,by_topic)),depths=dict(Counter(k.bit_length()-1 for k in order)),
                feature_firing_range=[float(prior.min()/len(data)),float(prior.max()/len(data))])
    (OUT/'training.json').write_bytes(compact(report))
    print(report,'seconds',round(time.monotonic()-start,2))
if __name__=='__main__':train()
