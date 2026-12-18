"""Construct a deeper tree over deduplicated feature vectors and train signed heads."""
from model15 import HERE,OUT,Lexical,base,PHRASES,INHIBIT,check,np,K,H
import itertools,re,json,random,heapq,time,sys,subprocess
from collections import Counter

from model15 import N,D

def records(words,ids):
    starts='|what is|what does|how does|how do|when did|where is|who did|why is|explain|brief|tell me about|what do we know about|how can|why do|what was|which|who|how much|what are|what is the purpose of|what is meant by|give a brief|describe|when was|explain how|why does|how many|how long|where can|which system|what kind of|when should|can you explain|how would|how often|who can|help me understand|give me an example of|what happens with|should I use|what did|why should|what does it mean|what exactly is|explain why'.lower().split('|')
    tails='|bitcoin|on the network|in bitcoin|in the system|for a bitcoin user|in a blockchain|in practice|in the bitcoin network|for my wallet|on a node|in the original client|to me|in brief|in simple words|for people|today|in the first version|in a transaction|in a block|for a new user|on the main network|in the white paper|for my coins|when mining|for a payment|for a miner|for a full node|for a beginner|on the chain|in simple language|in detail|in the bitcoin system|with examples|using bitcoin|in early bitcoin|for users|for my first payment|in the client|on a computer|in a private wallet|in the current system|when sending money'.split('|')
    # Compose raw bags once. Phrase rules are applied to each union.
    def raw(q):return frozenset(words.get(w,'') for w in re.findall('[a-z0-9]+',q))-{''}
    def frames(qs):
        result={}
        for q in qs:result.setdefault(raw(q),q)
        return result
    frame=frames([' '.join((a,'#',b)).strip() for a,b in itertools.product(starts,tails)])
    seen={};phrases=[]
    plus=[(k,set(p.split())) for k,ss in PHRASES.items() for p in ss]
    minus=[(k,set(p.split())) for k,ss in INHIBIT.items() for p in ss]
    for file in (base.ROOT/'seeds.txt',HERE/'training.txt'):
        for line in file.read_text().splitlines():
            label,*qs=line.split('|')
            y=base.TOPICS.index(label)
            for q in qs:
                if not raw(q):continue
                phrases.append(q)
                for r,pattern in frame.items():
                    prompt=pattern.replace('#',q)
                    if len(prompt)>96 or len(re.findall('[a-z0-9]+',prompt))>14:continue
                    u=r|raw(q)
                    v=set(u)
                    for w,x in plus:
                        if x<=u:v.add(w)
                    for w,x in minus:
                        if x<=u:v.discard(w)
                    key=tuple(sorted(ids[t] for t in v))
                    if key not in seen:seen[key]=(prompt,y)
                    elif seen[key] and seen[key][1]!=y:seen[key]=None
    print(len(phrases),'cues',len(frame),'frames',len(seen),'vectors',flush=True)
    return [(k,p[0],p[1]) for k,p in seen.items() if p]

def partition(data):
    # Split largest nonconstant buckets first using near-balanced disjunctions.
    queue=[(-len(data),1,list(range(len(data))))]
    nodes={}
    while len(queue)<N:
        size,j,rows=heapq.heappop(queue)
        n=-size
        counts=Counter(w for i in rows for w in data[i][0])
        candidates=[w for w,v in counts.items() if v<n]
        first=min(candidates,key=lambda w:abs(n-2*counts[w]))
        group=[first]
        left=[i for i in rows if first not in data[i][0]]
        if len(left)*2>n+1:
            for w in sorted(candidates,key=counts.get,reverse=True):
                if counts[w]>=len(left):continue
                trial=[i for i in left if w not in data[i][0]]
                if abs(n-2*len(trial))<abs(n-2*len(left)):
                    group.append(w);left=trial
                if len(left)*2<=n+1 or len(group)>=32:break
        mask=set(left)
        nodes[j]=group
        for s,child in enumerate([left,[i for i in rows if i not in mask]]):
            assert child
            heapq.heappush(queue,(-len(child),2*j+s,child))
    leaves={j:g for _,j,g in queue}
    order=[]
    def visit(j):
        if j in leaves:order.append(j)
        else:visit(2*j);visit(2*j+1)
    visit(1)
    return nodes,order,[leaves[j] for j in order]

def prepare():
    OUT.mkdir(exist_ok=True)
    adapter=Lexical()
    m,words=adapter.prepare(base.read())
    ids={w:i for i,w in enumerate(m['vocab'])}
    data=records(words,ids)
    print(len(data),'unambiguous',flush=True)
    assert len(data)>=N
    nodes,order,leaves=partition(data)
    print('depths',Counter(j.bit_length()-1 for j in order),flush=True)
    rng=random.Random(1515)
    vocab=sorted(set(w for x,_,_ in data for w in x))
    # Shared sparse projection of the expanded lexical dictionary.
    flags=[sorted(rng.sample(vocab,14)) for _ in range(D)]
    masks=[0]*len(ids)
    for j,group in enumerate(flags):
        for w in group:masks[w]|=1<<j
    classes=[[] for _ in range(K)]
    for i,g in enumerate(leaves):
        for r in g:
            x,q,y=data[r]
            bits=0
            for w in x:bits|=masks[w]
            classes[y].append((i,bits))
    reps=[data[g[0]][1] for g in leaves]
    model=dict(nodes=sorted(nodes.items()),order=order,flags=flags,words=words,vocab=m['vocab'])
    (OUT/'router.json').write_bytes(base.compact(model))
    (OUT/'reps.json').write_bytes(base.compact(reps))
    (OUT/'train.keys').write_text(''.join(','.join(map(str,x))+'\n' for x,_,_ in data))
    # In each class the samples are ordered by tree location.
    prior=np.zeros(D,dtype=np.uint32)
    offsets=[0]
    for cls in classes:
        assert len(cls)>=15
        offsets.append(offsets[-1]+len(cls))
    data32=np.array([v for cls in classes for v in cls],dtype='<u8')
    prior=np.unpackbits(data32[:,1].copy().view('u1').reshape(-1,8),axis=1,bitorder='little')[:,:D].sum(0)
    packed=np.stack([data32[:,0],data32[:,1],data32[:,1]>>32],axis=1)
    with (OUT/'rows.bin').open('wb') as f:
        for arr in ([N,K,D,len(data)],offsets,prior,packed):np.array(arr,dtype='<u4').tofile(f)
    print('ready',len(data),flush=True)

if __name__=='__main__':prepare()
