"""Quantized next-word model running inside a committed Tapscript."""
from pathlib import Path
import sys,json,re,zlib
HERE=Path(__file__).resolve().parent
OUT=HERE/'local-data'
sys.path.insert(0,str(HERE.parent/'v16'))
from model16 import (V16,base,PHRASES,INHIBIT,H,check,np,K,emitter,trace,push,
                     GUARD,leaf_for,take,UNKNOWN,display)

CAP=32
DECODER='5836f19a5d7b0064c0a3314b0e839da57e76f4493f9a8d9d533f43c503848819'

def bound(row,features,loc):
    # Use compile-time feature availability only. Preserve first-index ties.
    opts=[]
    for dest,b,(a,*u) in row:
        terms=[(f,k) for f,k in zip(features,u) if f in loc and k]
        def end(fn):return b+min(CAP,max(0,a+sum(fn(0,k) for f,k in terms)))
        lo,hi=end(min),end(max)
        opts.append((dest,b,a,terms,lo,hi))
    floor=max((x[4] for x in opts),default=0)
    return [x for x in opts if x[5]>=floor]

def page(group,loc):
    name,features,labels,states=group
    # Remap reachable suffix states so each transition is one Script number.
    ids={0:0,1:1,2:2}
    rows=[[],[],[]]
    i=1
    while i<len(rows):
        for dest,*rest in bound(states[list(ids)[i]],features,loc):
            if dest not in ids:
                ids[dest]=len(ids);rows.append([])
            rows[i].append((ids[dest],*rest))
        i+=1
    return [labels[i] for i in ids],rows

def interpret(body,offset):
    check(body[offset:offset+2]==b'\0\x63','vocabulary')
    buf=bytearray();offset+=2
    while body[offset]!=104:
        part,offset=take(body,offset);buf.extend(part)
    labels=json.loads(zlib.decompress(buf))
    *flat,sig=map(int,trace(body)[0].split())
    check(len(flat)==48 and sig==1+sum((i+1)*x for i,x in enumerate(flat)),'trace')
    j=flat[0]-1
    table=labels[str(j)];seq=flat[1:]
    check(seq[0]>2 and seq[-1]==0 and not any(seq[seq.index(0):]),'END')
    check(all(x==0 or 3<=x<len(table) for x in seq),'word ID')
    return j,flat,' '.join(table[x] for x in seq if x)

class V17(V16):
    def __init__(self):
        super().__init__()
        data=(OUT/'decoder.json').read_bytes()
        check(H(data).hex()==DECODER,'decoder mismatch')
        self.student=json.loads(data)
        check([x[0] for x in self.student]==self.names,'topic order')
        from refine import extend,adapt
        adapt(self,HERE/"hints.txt")
        corpus=json.loads((HERE/'corpus.json').read_bytes())
        self.student=[extend(g,c) for g,c in zip(self.student,corpus)]
        self.pin=H(self.pin+H(data)+b''.join(H((HERE/f).read_bytes()) for f in
                       ['model17.py','fit.py','refine.py','corpus.json','hints.txt']))
    def dense(self,q,bank=True):
        j=super().dense(q,bank)[0]
        flags=self.flags(q)
        name,features,labels,states=self.student[j]
        def score(opt):
            dest,b,(a,*u)=opt
            return b+max(0,min(CAP,a+sum(k for f,k in zip(features,u) if f in flags)))
        i=1;ids=[]
        for _ in range(47):
            i=max(states[i],key=score)[0]
            if not i:return j,ids,' '.join(labels[k] for k in ids)
            ids.append(i)
        raise ValueError('cycle')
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
        # Skip only rows too low to affect the winner or margin. Transition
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
            if upper<self.floor-2:continue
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
        stats['scored']=sum(hi>=self.floor-2 for lo,hi in bounds)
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
        graph={j:page(self.student[j],loc) for j in sorted(possible)}
        tables={j:pair[0] for j,pair in graph.items()}
        width=max(map(len,tables.values()))
        stats.update(graphs=len(graph),neurons=0)
        op(0x76,0x8b,0x6b)
        def score(opt,depth):
            _,b,a,terms,lo,hi=opt
            if lo==hi:num(lo);return
            stats['neurons']+=1
            num(a)
            for f,k in terms:
                pick(stack-loc[f]+depth+1)
                op(0x63);num(k);op(0x93,0x68)
            op(0,0xa4);num(CAP);op(0xa3);num(b);op(0x93)
        for j,(labels,rows) in graph.items():
            op(0x76);num(j);op(0x9c,0x63)
            for above,row in enumerate(reversed(rows+[[]]*(width-len(rows)))):
                if not row:num(0);continue
                num(row[0][0])
                if len(row)==1:continue
                score(row[0],above+1)
                for candidate in row[1:]:
                    score(candidate,above+2)
                    # [winner, best, challenger] -> [winner', best']
                    op(0x6e,0x9f,0x63,0x7b,0x75,0x77);num(candidate[0])
                    op(0x7c,0x67,0x75,0x68)
                op(0x75)
            op(0x67)
        op(0,0x69);op(*([0x68]*len(graph)))
        # The generated suffix ID feeds the next prediction until EOS.
        num(1)
        for _ in range(47):op(0x79,0x76,0x6b)
        op(0x91,0x69)
        drop(stack+1+width)
        op(0x51,0)
        for _ in range(48):op(0x6c,0x93,0x7d,0x93,0x7c)
        op(0x75)
        data=display(tables)
        stats.update(display=len(data),execution=len(code))
        return data+bytes(code)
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
