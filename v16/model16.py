"""Guarded vocabulary pages, interval bounds and local word-state numbering."""
import json,zlib,re
from network import Network,base,PHRASES,INHIBIT,HERE,OUT,H,check,np,K,D
from model15 import emitter,trace,push,GUARD,leaf_for
from wire_auth import take

UNKNOWN=24

def graphs(dec,j,cues):
    """Union of all reachable transitions. Never evaluate a prompt or select an answer."""
    nodes=[None,(0,1),(1,1)]
    edges=[(0,[])]
    labels=['','','']
    def index(p,t):
        if t==0:return 0
        if (p,t) not in nodes:
            nodes.append((p,t));labels.append(dec['phases'][p]['labels'][t])
        return nodes.index((p,t))
    i=1
    while i<len(nodes):
        p,state=nodes[i]
        nxt,rules=dec['phases'][p]['table'][state]
        opts=[]
        for topic,b,extra in rules:
            if j==topic:
                nxt=b
                opts=[(w,index(p,t)) for w,t in extra if w in cues]
                break
        edges.append((index(p,nxt),opts));i+=1
    return labels,edges

def display(tables):
    blob=zlib.compress(base.compact(tables),9)
    return b'\0\x63'+b''.join(push(blob[i:i+520]) for i in range(0,len(blob),520))+b'\x68'

def interpret(body,offset):
    """Render the VM result. Only call after canonical model and commitment checks."""
    check(body[offset:offset+2]==b'\0\x63','vocabulary')
    buf=bytearray();offset+=2
    while body[offset]!=104:
        part,offset=take(body,offset);buf.extend(part)
    labels=json.loads(zlib.decompress(buf))
    *flat,sig=map(int,trace(body)[0].split())
    check(len(flat)==48 and sig==1+sum((i+1)*x for i,x in enumerate(flat)),'trace')
    j=flat[0]-1
    table=labels[str(j)]
    text=[]
    for seq in (flat[1:24],flat[24:]):
        check(seq[0]>2 and seq[-1]==0 and not any(seq[seq.index(0):]),'END')
        check(all(x==0 or 3<=x<len(table) for x in seq),'word ID')
        s=' '.join(table[x] for x in seq if x)
        text.append(s[0].upper()+s[1:])
    return j,flat,' '.join(text)

class V16(Network):
    def __init__(self):
        super().__init__()
        # Pair spelling neighbours deterministically, independently of questions.
        # E.g. two words that differ in the initial letter can share one page.
        families={}
        for w in sorted(self.raw):
            if len(w)>=4:families.setdefault(w[1:],[]).append(w)
        self.twins={}
        for group in families.values():
            for a,b in zip(group[:len(group)//2],reversed(group)):
                self.twins[a]=b;self.twins[b]=a
        self.pin=H(self.c.pin+b''.join(H((HERE/f).read_bytes()) for f in
                        ('network.py','model16.py','semantic.txt','cues.txt')))
    def route(self,q):return self.c.route(q)
    def program(self,q,route=None,stats=None):
        result=self.compile_page(q,route,stats,False)
        if len(result)+506+2*len(q)>=10000:
            result=self.compile_page(q,route,stats,True)
        return result
    def compile_page(self,q,route,stats,narrow):
        c=self.c
        i=self.route(q) if route is None else route
        code,op,_,num,pick,drop=emitter()
        stats={} if stats is None else stats
        n=len(q)
        check(1<=n<=96 and q.isascii() and q.isprintable(),'input length or encoding')
        op(0x74);num(n+2);op(0x9d)
        # Construct a recognizer for a finite language of complete ASCII runs.
        # Each word can independently match or change to a non-vocabulary word.
        # A changed word can affect the route, which Script checks below.
        runs=list(re.finditer('[a-zA-Z0-9]+',q))
        check(1<=len(runs)<=14 and max(len(m[0]) for m in runs)<=15,'word limit')
        known=set(c.ids)|{w for entries in self.side.values() for term,_ in entries for w in term}
        known.update(t.strip('!') for _,rules in self.rules for s in rules for t in s.split())
        alternatives={}
        for m in runs:
            word=m[0].lower()
            if not narrow and word in self.twins:
                a,b=sorted([word,self.twins[word]])
                upper=m[0][0].isupper()
                if a[0].isalpha()==b[0].isalpha():
                    alternatives[m.start()]=(b[0].upper() if upper else b[0],a,b,a[0].upper() if upper else a[0])
                    continue
            # Otherwise the optional spelling has no cues and preserves boundaries.
            for k in reversed(range(len(word))):
                for z in 'xzjqvkwfb1239876':
                    other=word[:k]+z+word[k+1:]
                    if other!=word and other not in self.raw and self.key(other) not in known:
                        alternatives[m.start()+k]=(z,word,None,m[0][k]);break
                else:continue
                break
        loc={};raw={};extra={}
        stack=n+2
        for index,ch in enumerate(q):
            pick(stack-3-index);num(ord(alternatives[index][3] if index in alternatives else ch))
            if index not in alternatives:
                op(0x88);continue
            z,w,twin,_=alternatives[index]
            op(0x87,0x76,0x64)
            pick(stack-3-index+1);num(ord(z));op(0x88,0x68)
            dest=raw if w in self.raw else extra
            dest.setdefault(self.key(w),[]).append(stack)
            stack+=1
            if twin:
                op(0x76,0x91)
                raw.setdefault(self.key(twin),[]).append(stack)
                stack+=1
        stats['ascii']=len(code)
        def combine(positions,opcode,above=0):
            if not positions:num(0)
            for a,d in enumerate(positions):
                pick(stack-1-d+above+int(a>0))
                if a:op(opcode)
        def cache(positions):
            nonlocal stack
            if len(positions)==1:return positions[0]
            combine(positions,0x9b);stack+=1
            return stack-1
        original={w:cache(p) for w,p in sorted(raw.items())}
        loc=original.copy()
        for w in sorted(set(PHRASES)|set(INHIBIT)):
            choices=[]
            if w in original:choices.append(original[w])
            for clause in PHRASES.get(w,[]):
                if set(clause.split())<=original.keys():
                    combine([original[t] for t in clause.split()],0x9a)
                    choices.append(stack);stack+=1
            if not choices:continue
            loc[w]=cache(choices)
            for clause in INHIBIT.get(w,[]):
                if set(clause.split())<=original.keys():
                    combine([original[t] for t in clause.split()],0x9a)
                    op(0x91);pick(stack-loc[w]);op(0x9a)
                    loc[w]=stack;stack+=1
        # Only the immutable v15 features reach the tree.
        vocab=c.adapter.m['vocab']
        for group,side in c.path(i):
            combine([loc[vocab[k]] for k in group if vocab[k] in loc],0x9b)
            num(side);op(0x9d)
        stats['route_end']=len(code)
        for w,positions in sorted(extra.items()):
            loc[w]=cache(positions+([loc[w]] if w in loc else []))
        groups={}
        for h,group in enumerate(c.flags):
            refs=[loc[vocab[k]] for k in group if vocab[k] in loc]
            if refs:groups[h]=cache(refs)
        # Share one signed sum across every four-variable polarity pattern.
        # If the first coefficient is negative, subtract the opposite sum.
        # The first sign is fixed positive, so four flags need just eight cells.
        packed=[]
        for a in range(0,len(groups),4):
            group=list(groups)[a:a+4]
            positions=[]
            for mask in range(1<<(len(group)-1)):
                pick(stack-1-groups[group[0]])
                for z,h in enumerate(group[1:]):
                    pick(stack-groups[h]);op(0x94 if mask>>z&1 else 0x93)
                op(0x76,0x93)
                positions.append(stack);stack+=1
            packed.append((group,positions))
        W=2*np.unpackbits(c.weights[i],axis=1,bitorder='little').astype(int)-1
        intercept=2*self.bias-W.sum(axis=1)
        # Always compute ALL 99 scores. Only the rendering and transition
        # tables can be omitted. For unusually broad vocabulary pages,
        # further constrain a fixed prefix of feature names in Script.
        forced=set()
        if narrow:
            for w in sorted(loc)[:-2]:
                if w in INHIBIT:continue
                pick(stack-1-loc[w]);op(0x69)
                forced.add(w)
        stats['narrow']=narrow
        bounds=[]
        num(UNKNOWN);num(-1000000);num(-1000000)
        possible={UNKNOWN}
        for j in range(K):
            terms=[((w,),v) for w,v in self.linear[j] if w in loc]
            terms.extend((t,v) for t,v in self.side[j] if set(t)<=loc.keys())
            terms=[(t,2*v) for t,v in terms]
            upper=int(intercept[j])+sum(max(0,v) for t,v in terms)+2*sum(int(W[j,k]>0) for k in groups)
            lower=int(intercept[j])+sum(v for t,v in terms if v<0 or set(t)<=forced)
            lower-=2*sum(int(W[j,k]<0) for k in groups)
            bounds.append((lower,upper))
            num(int(intercept[j]))
            # Exact signed products. Each cached feature is a Script Boolean.
            for group,positions in packed:
                sign=W[j,group[0]]
                mask=sum(1<<z for z,h in enumerate(group[1:]) if W[j,h]!=sign)
                pick(stack+3-positions[mask]);op(0x93 if sign>0 else 0x94)
            for phrase,weight in terms:
                combine([loc[w] for w in phrase],0x9a,4)
                op(0x63);num(abs(weight));op(0x93 if weight>0 else 0x94,0x68)
            # [winner,runner,best,score] -> [winner',runner',best']
            op(0x6e,0x9f,0x63,0x72,0x6d);num(j)
            op(0x7b,0x7b,0x67,0x7b,0xa4,0x7c,0x68)
        op(0x7c,0x78,0x7c,0x94);num(3);op(0x9f,0x7c);num(self.floor)
        op(0x9f,0x9b,0x63,0x75);num(UNKNOWN);op(0x68)
        threshold=max([self.floor]+[lo for lo,hi in bounds])
        possible.update(j for j,(_,hi) in enumerate(bounds) if hi>=threshold)
        stats['scored']=K
        for topic,clauses in self.rules:
            tests=[]
            for s in clauses:
                if any(w[0] not in '!@' and w not in loc for w in s.split()):continue
                if any(w[0]=='@' and self.names.index(w[1:]) not in possible for w in s.split()):continue
                tests.append([w for w in s.split() if w[0]!='!' or w[1:] in loc])
            if not tests:continue
            for a,terms in enumerate(tests):
                if not terms:num(1)
                for b,w in enumerate(terms):
                    extra_depth=int(a>0)+int(b>0)
                    if w.startswith('@'):
                        pick(extra_depth);num(self.names.index(w[1:]));op(0x9c)
                    else:
                        pick(stack-loc[w.lstrip('!')]+extra_depth)
                        if w.startswith('!'):op(0x91)
                    if b:op(0x9a)
                if a:op(0x9b)
            j=self.names.index(topic);possible.add(j)
            op(0x63,0x75);num(j);op(0x68)
        stats['score_end']=len(code)
        graph={j:graphs(self.dec,j,loc) for j in sorted(possible)}
        stats['graphs']=len(graph)
        tables={j:pair[0] for j,pair in graph.items()}
        width=max(map(len,tables.values()))
        op(0x76,0x8b,0x6b)
        for j,(labels,edges) in graph.items():
            op(0x76);num(j);op(0x9c,0x63)
            for above,(default,opts) in enumerate(reversed(edges+[(0,[])]*(width-len(edges)))):
                for w,target in opts:
                    pick(stack-loc[w]+above);op(0x63);num(target);op(0x67)
                num(default);op(*([0x68]*len(opts)))
            op(0x67)
        op(0,0x69);op(*([0x68]*len(graph)))
        for start,count in ((1,23),(2,24)):
            num(start)
            for _ in range(count):op(0x79,0x76,0x6b)
            op(0x91,0x69)
        drop(stack+1+width)
        op(0x51,0)
        for _ in range(48):op(0x6c,0x93,0x7d,0x93,0x7c)
        op(0x75)
        data=display(tables)
        stats.update(display=len(data),execution=len(code))
        return data+bytes(code)
    def leaf(self,pub,q,route=None):
        return leaf_for(pub,q.encode('ascii'),push(self.pin)+b'\x75'+self.program(q,route))
    def read(self,pub,leaf):
        prefix=push(pub)+GUARD+b'\0\0'
        check(leaf.startswith(prefix),'authorization')
        pos=len(prefix);chars=bytearray()
        while leaf[pos]==1 and len(chars)<96:
            chars.append(leaf[pos+1]);pos+=2
        q=chars.decode('ascii')
        check(leaf==self.leaf(pub,q),'noncanonical script')
        j,ids,answer=interpret(leaf[len(prefix)-2:],pos+34-len(prefix)+2)
        return q,ids,answer
