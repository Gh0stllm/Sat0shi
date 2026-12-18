"""Bipolar residuals compiled to ordinary Script. No model call in the reader."""
from train14 import OUT,WIDTH,DEPTH,N,K,M,base,features,digest
from compiler import SCRATCH,compile_slot,tapleaf,branch
from compile_script import emitter,dictionary
from features import PHRASES,INHIBIT
from generate import build,trace,decode_trace,lexicon
from learn import render
from wire import H,commit_root
from wire_auth import check,push
from functools import lru_cache
import json, numpy as np

def numbers():
    table={}
    for n in range(-WIDTH,WIDTH+1):
        code,op,_,num,_,_=emitter()
        num(n)
        table[n]=bytes(code)
    return table

NUM=numbers()
NEG=b'\x8f'
def magnitude():
    # [prior, score] -> [prior + sign(score) * staircase(abs(score))]
    b,op,_,num,_,_=emitter()
    op(0x76,0,0x9f,0x6b,0x90,0)
    for t in (8,16,24,32,48,64):
        op(0x78);num(t);op(0xa2,0x63,0x52,0x93,0x68)
    op(0x77,0x6c,0x63,0x8f,0x68,0x93)
    return bytes(b)
SCALE=magnitude()

def encode_hidden(flags,depths):
    b,op,_,num,pick,drop=emitter()
    for above,group in enumerate(reversed(flags)):
        for n,i in enumerate(group):
            pick(depths[i]+above+int(n>0))
            if n:op(0x9b)
    # The sum is cached once, then shared across all 99 topic logits.
    num(0)
    for i in range(WIDTH):pick(i+1);op(0x93)
    return bytes(b)

def dictionary8(above,positions):
    # 8 signs at a time. Each entry contains real OP_PICK/ADD operations.
    picks=[]
    for pos in positions[1:]:
        b,op,_,_,pick,_=emitter()
        pick(pos+above+1);op(0x93)
        picks.append(bytes(b))
    tables=[]
    for i in range(0,WIDTH,8):
        tables.append([b''.join(picks[i+k] for k in range(8) if mask>>k&1) for mask in range(256)])
    b,op,_,_,pick,_=emitter()
    op(0x76,0x93);pick(positions[0]+above+1);op(0x94)
    return tables,bytes(b)

def linear(above,positions):
    """Direct signed sum for equivalence tests, using every original bit."""
    picks=[]
    for pos in positions[1:]:
        b,_,_,_,pick,_=emitter()
        pick(pos+above+1);picks.append(bytes(b))
    return picks

def read(name):
    return json.loads((OUT/name).read_bytes())

class Model:
    def __init__(self):
        self.stats=read('training.json')
        for name,want in self.stats['hashes'].items():
            check(H((OUT/name).read_bytes()).hex()==want,'changed '+name)
        meta=read('router.json')
        self.old=json.loads((base.OUT/'model.json').read_bytes())
        check(digest(self.old)==meta['parent'],'parent model mismatch')
        self.nodes=dict(meta['nodes'])
        self.order=meta['order']
        self.indices={v:i for i,v in enumerate(self.order)}
        self.flags=meta['flags']
        self.weights=np.memmap(OUT/'weights.bin',dtype='u1',mode='r',shape=(N,K,WIDTH//8))
        self.centers=np.memmap(OUT/'center.bin',dtype='<i2',mode='r',shape=(N,K))
        self.reps=read('reps.json')
        self.slots=[];self.positions=[None]*(WIDTH+1)
        stats={}
        self.code=build(slots=self.slots,cache=self.positions,stats=stats)
        self.end=sum(list(stats.values())[:6])
        self.labels=lexicon(self.code)
        self.maps={above:dictionary8(above,self.positions) for above in (3,4)}
        self.picks={above:linear(above,self.positions) for above in (3,4)}
        self.hidden=encode_hidden(self.flags,self.slots[0][3])
        self.count=len(set(dictionary(M).values()))+len((set(PHRASES)|set(INHIBIT))&set(M['vocab']))+2+len(self.positions)
        self.inverse=bytes(255-i for i in range(256))
        self.signs=np.unpackbits(np.arange(256,dtype=np.uint8)[:,None],axis=1).sum(axis=1)
        self.invert=(self.signs[self.weights].sum(axis=2)>WIDTH//2)
    def select(self,q):
        active=set(features(q))
        j=1
        while j in self.nodes:
            j=j*2+int(not active.isdisjoint(self.nodes[j]))
        return self.indices[j]
    def path(self,i):
        node=self.order[i]
        for s in range(node.bit_length()-2,-1,-1):
            yield self.nodes[node>>(s+1)],(node>>s)&1
    def parent(self,i):
        j=self.order[i]
        return (j>>(j.bit_length()-base.DEPTH-1))-base.BINS
    @lru_cache(maxsize=16)
    def layout(self,parent,probe):
        # Shared v12 program with parent v13 residuals interleaved at slots.
        residual={}
        for j,term,w in self.old['experts'][parent]:
            residual.setdefault(j,[]).append((term,w))
        start=self.slots[0][0]
        chunks=[];buf=bytearray()
        for stop,index,above,depths in self.slots[1:]:
            buf.extend(self.code[start:stop])
            if index==-2 or index in residual:
                buf.extend(compile_slot(index,above,depths,(),residual,True))
            if 0<=index<K:
                check(index==len(chunks),'noncanonical topic order')
                chunks.append((bytes(buf),above));buf.clear()
            start=stop
        if probe:
            buf.extend(self.code[start:self.end])
            buf.extend(b'\x8b\x6b'+b'\x6d'*(self.count//2)+b'\x75'*(self.count%2)+b'\x6c')
        else:buf.extend(self.code[start:])
        return chunks,bytes(buf)
    def guard(self,i):
        return compile_slot(-1,0,self.slots[0][3],self.path(i),{},True)
    def head(self,i,j,above,mode):
        row=self.weights[i,j].tobytes()
        if mode=='direct':
            terms=b''.join(p+(b'\x93' if row[k//8]>>(k%8)&1 else b'\x94') for k,p in enumerate(self.picks[above]))
        else:
            tables,finish=self.maps[above]
            neg=self.invert[i,j]
            if neg:row=row.translate(self.inverse)
            terms=b''.join(t[b] for t,b in zip(tables,row))
            terms+=finish+(NEG if neg else b'')
        return b'\x00'+terms+NUM[-int(self.centers[i,j])]+b'\x93'+SCALE
    def program(self,i,mode='compact',probe=False):
        chunks,end=self.layout(self.parent(i),probe)
        parts=[SCRATCH,self.code[:self.slots[0][0]],self.guard(i),self.hidden]
        for j,(chunk,above) in enumerate(chunks):
            parts.extend((chunk,self.head(i,j,above,mode)))
        parts.append(end)
        return b''.join(parts)
    def evaluate(self,q,mode='compact'):
        i=self.select(q)
        ids=decode_trace(trace(self.program(i,mode),[q])[0],self.labels)
        return i,ids,render(self.labels,ids)

class Scripts:
    def __init__(self,c,pub):
        self.c=c
        self.prefix=push(pub)+b'\xad'
    @lru_cache(maxsize=32)
    def __getitem__(self,i):
        if not 0<=i<N:raise IndexError(i)
        return self.prefix+self.c.program(i)

class Commitment:
    """Hash all leaves but keep only the tree and a small script cache."""
    def __init__(self,c,pub):
        self.codes=Scripts(c,pub)
        level=[]
        self.lengths=[]
        for i in range(N):
            code=self.codes[i]
            self.lengths.append(len(code))
            level.append(tapleaf(code))
        self.levels=[level]
        for _ in range(DEPTH):
            level=[branch(a,b) for a,b in zip(level[::2],level[1::2])]
            self.levels.append(level)
        self.root=level[0]
        self.spk,self.base=commit_root(self.root)
    def control(self,i):
        return self.base+b''.join(self.levels[d][(i>>d)^1] for d in range(DEPTH))
