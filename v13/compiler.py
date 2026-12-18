"""Compile a fixed tree of expert programs. No prompt or answer in a leaf."""
from training import ROOT, OUT, M, K, DEPTH, BINS, digest, route, features
from compile_script import emitter
from generate import build, trace, decode_trace, lexicon
from learn import render
from wire import tag, field, H, commit_root
from wire_auth import push
import json

# The v12 interpreter expects two empty scratch cells below the characters.
# Check both witness items before parsing. No extra input survives the parser.
SCRATCH=bytes.fromhex('748c7982009d75748c8c7982009d75')

def compile_slot(index,above,depths,path,weights,calibrated):
    code,op,_,num,pick,_=emitter()
    if index==-2:
        # winner, best, gap. A clear absolute score can win on a smaller
        # margin. The stock v12 comparison remains at gap < 5.
        if calibrated:
            op(0x78);num(64);op(0xa2,0x63);num(4);op(0x93,0x68)
    elif index==-1:
        # A valid Merkle path alone does not establish correct expert selection.
        for words,side in path:
            for n,i in enumerate(words):
                pick(depths[i]+int(n>0))
                if n:op(0x9b)                       # BOOLOR
            num(side); op(0x9d)                    # NUMEQUALVERIFY
    else:
        for term,v in weights.get(index,()):
            for n,i in enumerate(term):
                pick(depths[i]+above+n)
                if n:op(0x9a)                     # BOOLAND
            op(0x63);num(abs(v));op(0x93 if v>0 else 0x94,0x68)
        if calibrated:
            # Clamp only the local correction, before adding the shared terms.
            num(M['bias'][index]-24);op(0xa4)
            num(M['bias'][index]+24);op(0xa3)
    return bytes(code)

class Compiler:
    def __init__(self,calibrated=True):
        self.calibrated=calibrated
        self.model=json.loads((OUT/'model.json').read_bytes())
        assert digest(self.model)==json.loads((OUT/'training.json').read_bytes())['model_sha256']
        self.tree=self.model['tree']
        self.slots=[]
        self.v12=build(slots=self.slots)
        assert self.v12==(ROOT.parent/'regtest/generator.tapscript').read_bytes()
        self.labels=lexicon(self.v12)
        self.end=sum(list(self.parts().values())[:6])
    def parts(self):
        stats={}
        assert build(stats=stats)==self.v12
        return stats
    def path(self,i):
        node=BINS+i
        for shift in range(DEPTH-1,-1,-1):
            yield self.tree[node>>(shift+1)], (node>>shift)&1
    def program(self,i,probe=False):
        code=bytearray(SCRATCH)
        start=0
        weights={}
        for j,term,v in self.model['experts'][i]:
            weights.setdefault(j,[]).append((term,v))
        for stop,index,above,depths in self.slots:
            if index>=0 and index not in weights:continue
            code.extend(self.v12[start:stop])
            code.extend(compile_slot(index,above,depths,self.path(i),weights,self.calibrated))
            start=stop
        if probe:
            # Return the topic (+1, because zero fails VERIFY) for evaluation only.
            code.extend(self.v12[start:self.end])
            code.extend(b'\x8b\x6b')
            from compile_script import dictionary
            from features import PHRASES, INHIBIT
            count=len(set(dictionary(M).values()))+len((set(PHRASES)|set(INHIBIT)) & set(M['vocab']))+2
            code.extend(b'\x6d'*(count//2)+b'\x75'*(count%2)+b'\x6c')
        else:code.extend(self.v12[start:])
        return bytes(code)
    def evaluate(self,q):
        i=route(self.tree,features(q))
        line=trace(self.program(i),[q])[0]
        ids=decode_trace(line,self.labels)
        return i,ids,render(self.labels,ids)

def tapleaf(code):
    return tag('TapLeaf',b'\xc0'+field(code))

def branch(x,y):
    return tag('TapBranch',min(x,y)+max(x,y))

class Bank:
    def __init__(self,c,pub):
        self.codes=[push(pub)+b'\xad'+c.program(i) for i in range(BINS)]
        self.levels=[[tapleaf(code) for code in self.codes]]
        for _ in range(DEPTH):
            prev=self.levels[-1]
            self.levels.append([branch(a,b) for a,b in zip(prev[::2],prev[1::2])])
        self.root=self.levels[-1][0]
        self.spk,self.base=commit_root(self.root)
    def control(self,i):
        return self.base+b''.join(self.levels[d][(i>>d)^1] for d in range(DEPTH))
