"""Canonical Script reader and compiler for the distilled checkpoint."""
import json,copy

from student_inputs import BASE as HERE,new_topics,V17
from model17 import CAP,base,H,check,GUARD,leaf_for,push
from refine import extend
OUT=HERE/'local-data'

def install_pages(m):
    additional=list(new_topics(m))
    m.old=copy.copy(m)
    m.rules=m.rules.copy()
    m.names=list(m.names)+[item[0] for item in additional]
    # Added subjects use manual cue rules. Later matches take precedence.
    for label,tests,_,_,_ in sorted(additional,key=lambda item:item[0]=='coding7'):
        m.rules.append((label,tests))

def topic(m,q,bank=True):
    flags=m.flags(q)
    choice=V17.dense(m.old,q,bank)[0]
    for label,tests in m.rules[len(m.old.rules):]:
        if any(set(clause.split())<=flags for clause in tests):
            choice=m.names.index(label)
    return choice

class V18(V17):
    def __init__(self):
        super().__init__()
        install_pages(self)
        dist=HERE/'student'
        hashes=(dist/'distill.json').read_bytes()
        manifest=json.loads(hashes)
        corpus=(dist/'corpus.json').read_bytes()
        decoder=(dist/'decoder.json').read_bytes()
        check(H(corpus).hex()==manifest['corpus'] and H(decoder).hex()==manifest['decoder'],'student digest')
        groups=json.loads(decoder)
        data=json.loads(corpus)
        check([g[0] for g in groups]==[r[0] for r in data]==self.names,'teacher topics')
        self.student=[extend(g,c) for g,c in zip(groups,data)]
        self.pin=H(self.pin+H(hashes)+b''.join(H((HERE/f).read_bytes()) for f in
                   ['model18.py','student_inputs.py','domains.txt','extra.txt']))
    def dense(self,q,bank=True):
        j=topic(self,q,bank)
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
