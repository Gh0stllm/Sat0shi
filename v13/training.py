"""Train a sparse integer residual classifier per leaf. No evaluation files here."""
from pathlib import Path
import sys, json, random, re, hashlib, itertools, statistics, time
from collections import Counter, defaultdict
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / 'regtest'))
from compile_script import read, dictionary
from features import PHRASES, INHIBIT

M = read()
VOCAB = {w:i for i,w in enumerate(M['vocab'])}
TOPICS = [row[0] for row in M['topics']]
WORDS = dictionary(M)
K = len(TOPICS)
DEPTH = 10
BINS = 1 << DEPTH
OUT = ROOT/'local-data'
def compact(obj):
    return json.dumps(obj,separators=(',',':'),sort_keys=True).encode()
def digest(obj):
    return hashlib.sha256(compact(obj)).hexdigest()

def features(q):
    if not re.fullmatch('[ -~]{1,96}',q):
        raise ValueError('printable ASCII, 1..96 characters')
    w = re.findall('[a-z0-9]+',q.lower())
    if not 1 <= len(w) <= 14 or max(map(len,w)) > 15:
        raise ValueError('word limit')
    raw = {WORDS.get(t,'') for t in w}
    active = raw.intersection(VOCAB)
    for key,choices in PHRASES.items():
        if any(raw.issuperset(c.split()) for c in choices):
            active.add(key)
    for key,choices in INHIBIT.items():
        if any(raw.issuperset(c.split()) for c in choices):
            active.discard(key)
    return tuple(sorted(VOCAB[t] for t in active if t in VOCAB))

def examples():
    # Compositional keyword queries. Vary the question frame independently
    # of the label, never treat paraphrase count as independent supervision.
    starts = ('','what is','what does','how does','how do','when did','where is',
        'who did','why is','explain','brief','tell me about','what do we know about',
        'how can','why do','what was','which','who','how much','what are',
        'what is the purpose of','what is meant by','give a brief','describe')
    contexts = ('','bitcoin','on the network','in bitcoin','in the system',
        'for a bitcoin user','in a blockchain','in practice','in the bitcoin network',
        'for my wallet','on a node','in the original client','to me','in brief',
        'in simple words','for people','today','in the first version')
    queries, ambiguous, cues = {},set(),0
    data = (ROOT/'seeds.txt').read_text().strip().splitlines()
    assert sorted(l.split('|')[0] for l in data) == sorted(TOPICS)
    for line in data:
        topic,*seeds = line.split('|')
        y = TOPICS.index(topic)
        for phrase in seeds:
            if not features(phrase):
                continue
            cues+=1
            for a,b in itertools.product(starts,contexts):
                q=' '.join(filter(None,(a,phrase,b)))
                try: x=features(q)
                except ValueError: continue
                if queries.setdefault(x,(q,y))[1]!=y:
                    ambiguous.add(x)
    return [(x,q,y) for x,(q,y) in sorted(queries.items()) if x not in ambiguous],cues,len(ambiguous)

def baseline(x):
    z=M['bias'][:K]
    for i in x:
        for j,v in M['rows'][i]:
            if j<K:z[j]+=v
    return z

def route(tree,x):
    node=1
    while node < len(tree):
        node=2*node+int(not set(tree[node]).isdisjoint(x))
    return node-len(tree)

popcount=getattr(int,'bit_count',lambda x:bin(x).count('1'))

def partition(data):
    # Learn sparse OR tests. Candidate groups are built from random
    # permutations of non-constant features, then optimized for balance.
    rng=random.Random(13001)
    tree=[None]*BINS
    leaves=[]
    def split(node,rows):
        if node>=BINS:
            assert node==BINS+len(leaves)
            leaves.append(rows)
            return
        n=len(rows)
        cols=defaultdict(list)
        for i,r in enumerate(rows):
            for w in data[r][0]:cols[w].append(i)
        # Build bitsets using little-endian packed bytes, linear in data size.
        bits={}
        for w,indices in cols.items():
            if len(indices)==n:continue
            b=bytearray((n+7)//8)
            for i in indices:b[i>>3]|=1<<(i&7)
            bits[w]=int.from_bytes(b,'little')
        best=None
        for _ in range(14):
            keys=list(bits)
            rng.shuffle(keys)
            keys.sort(key=lambda w:(2*len(cols[w])>n, -len(cols[w])*rng.random()))
            mask=0
            selected=[]
            for w in keys:
                candidate=mask|bits[w]
                gap=abs(n-2*popcount(candidate))
                if gap>=abs(n-2*popcount(mask)):continue
                selected.append(w)
                mask=candidate
                rank=(gap,len(selected),tuple(sorted(selected)))
                if best is None or rank<best[0]: best=(rank,mask)
                if gap<=1 or len(selected)>=48:break
        if not best:raise ValueError(('No nonconstant feature',node,n,len(bits)))
        (_,_,words),mask=best
        tree[node]=words
        first,second=[],[]
        for r in rows:
            (second if not set(words).isdisjoint(data[r][0]) else first).append(r)
        split(node*2,first)
        split(node*2+1,second)
    split(1,list(range(len(data))))
    return tree,leaves

def fit(rows,data,leaf):
    # Integer multiclass margin updates against the frozen v12 logits.
    # Unigrams transfer between phrasings, pairs capture word interactions.
    rng=random.Random(777+leaf)
    w=defaultdict(Counter)
    samples=[]
    for i in rows:
        x,q,y=data[i]
        terms=[(f,) for f in x]+list(itertools.combinations(x,2))
        samples.append((terms,baseline(x),y))
    updates=0
    for epoch in range(5):
        rng.shuffle(samples)
        for terms,prior,y in samples:
            z=prior.copy()
            for term in terms:
                for j,v in w[term].items():z[j]+=v
            z[y]-=18
            r=max(range(K),key=z.__getitem__)
            if r==y:continue
            updates+=1
            for t in terms:
                step=len(t)
                for j,s in [(y,step),(r,-step)]:
                    w[t][j]=max(-16,min(16,w[t][j]+s))
    params=sorted((j,t,v) for t,c in w.items() for j,v in c.items() if v)
    return params,updates

def train():
    start=time.perf_counter()
    data,cues,amb=examples()
    tree,buckets=partition(data)
    print(len(data),'unique training vectors, smallest expert',min(map(len,buckets)),flush=True)
    experts=[]; updates=[]; reps=[]
    for i,rows in enumerate(buckets):
        p,n=fit(rows,data,i)
        experts.append(p);updates.append(n)
        reps.append(data[rows[0]][1])
        assert all(route(tree,data[r][0])==i for r in rows)
    model=dict(tree=tree,experts=experts)
    lengths=list(map(len,buckets))
    report=dict(seed_sha256=hashlib.sha256((ROOT/'seeds.txt').read_bytes()).hexdigest(),
        model_sha256=digest(model),seed_phrases=cues,unique_training_vectors=len(data),
        discarded_ambiguous=amb,experts=BINS,trained=sum(u>0 for u in updates),
        distinct_residuals=len(set(map(digest,experts))),min_rows=min(lengths),
        median_rows=statistics.median(lengths),max_rows=max(lengths),
        min_updates=min(updates),router_tests=BINS-1,router_feature_references=sum(map(len,tree[1:])),
        residual_nonzero=sum(map(len,experts)),shared_classifier_nonzero=sum(map(len,M['rows'])),
        shared_bias_positions=len(M['bias']))
    OUT.mkdir(exist_ok=True)
    (OUT/'model.json').write_bytes(compact(model))
    (OUT/'representatives.json').write_bytes(compact(reps))
    (OUT/'training.json').write_bytes(compact(report))
    print(report,'seconds',round(time.perf_counter()-start,2))
    assert report['trained']==report['distinct_residuals']==BINS
if __name__=='__main__':train()
