"""Shared fixed classifier, ASCII dictionary and Bitcoin Script emitter for v12."""
from pathlib import Path
import json,re
from reader import emit_reader
from features import emit_features
from scoring import emit_scores
from lookup import arrange,emit_lookup
from hashlib import sha256
ROOT=Path(__file__).resolve().parent
def read(name='model.json'):return json.loads((ROOT/name).read_text())
N=14
LIMIT=96
def packed(w):
    # Script reads right to left. Three groups of 5 nonzero base-64 digits.
    v=[0,0,0]
    for i,c in enumerate(w[::-1]):
        if i in (5,10):v=v[1:]+[0]
        v[2]=v[2]*64+(ord(c)-96 if c.isalpha() else ord(c)-21)
    return tuple(v)
def dictionary(m):
    cfg=read('english.json')
    extra=set('mother father sister recommend competing thunder heart weather cricket food table flight car homework recipe python movie bike rain climbing thunder road hockey country poem songs songs joke jokes games sports baseball disease medicine claude pizza math football music you yourself your are is this it can about introduce name describe do who what model purpose ai called identify new help trained assistant bot sat0shi one a nakamoto private public secret digital key signature seed phrase recovery electronic cash peer proof work double spend soft hard fork hash rate paper white block chain self satoshi bitcoin mine miner hardware'.split())
    domain=set(cfg['domain'])
    vocab=set(m['vocab'])
    mapping={}
    for w in sorted(vocab|set(cfg['alias'])|domain|extra):
        if not re.fullmatch('[a-z0-9]{1,15}',w):continue
        t=cfg['alias'].get(w,w)
        if w in ('sat0shi','nakamoto','one','a','you','your','yourself','are','is','it','this','do','can','about','introduce','describe','identify','self','trained','bot','assistant','white'):t=w
        if w in ('ur','u','urself','r'):t={'ur':'your','u':'you','urself':'yourself','r':'are'}[w]
        if t in vocab or t in domain or t in extra:mapping[w]=t
    mapping.update(recommend='recommend',rewarded='reward',validation='verify',inscription='ordinals',inscriptions='ordinals',doublepay='doublespend',maker='creator',u='you',ur='your',urself='yourself',r='are',s='is',sat0shi='sat0shi',trained='trained',yourself='yourself',whats='what',whos='who',blockchains='blockchain')
    return mapping
def emitter():
    code=bytearray()
    def op(*args):code.extend(args)
    def push(b):
        assert 1 <= len(b)<=255
        if len(b)==1 and (1<=b[0]<=16 or b[0]==129):
            op(b[0]+80 if b[0]!=129 else 79)
        else:
            if len(b)<76:op(len(b))
            else:op(0x4c,len(b))
            code.extend(b)
    def num(n):
        if n==-1:op(0x4f);return
        if 0<=n<=16:op(n+80 if n else 0);return
        b=bytearray()
        v=abs(n)
        while v:b.append(v&255);v>>=8
        if b[-1]&128:b.append(0)
        if n<0:b[-1]|=128
        push(b)
    def pick(n):
        if n==0:op(0x76)
        elif n==1:op(0x78)
        else:num(n);op(0x79)
    def drop(n):
        op(*([0x6d]*(n//2)))
        if n%2:op(0x75)
    return code,op,push,num,pick,drop

