"""Shared SAT0SHI v16 training and dense reference. No scores enter the compiler."""
import re,sys,json
from collections import Counter,defaultdict
from pathlib import Path
HERE=Path(__file__).resolve().parent
OUT=HERE/'local-data'
sys.path.insert(0,str(HERE.parent/'v15'))
from model15 import V15,K,N,D,base,PHRASES,INHIBIT,active,np,H,check,fit
from learn import predict,render

STOP=set("a an the is are am in as and from with can get we by should does do you i my when it s what why who how which on to of for this was did bitcoin satoshi btc coin payment miner block transaction key wallet".split())

def words(text):
    return re.findall('[a-z0-9]+',text.lower())

def train(c):
    # The auxiliary dictionary never changes the expert route.
    alias=c.adapter.words
    def key(w):
        if w in alias:return alias[w]
        if w.endswith('s') and len(w)>3:return alias.get(w[:-1],w[:-1])
        return w
    rows=defaultdict(Counter)
    for path,gain in [(HERE/'cues.txt',1),(HERE/'semantic.txt',3)]:
        for line in path.read_text().splitlines():
            if not line or line.startswith('#'):continue
            topic,*phrases=line.split('|')
            j=c.names.index(topic)
            for phrase in phrases:
                terms=tuple(sorted(set(map(key,words(phrase)))))
                if not terms or set(terms)<=STOP and len(terms)==1:continue
                rows[terms][j]=max(gain,rows[terms][j])
    side=defaultdict(list)
    for terms,counts in rows.items():
        for j,gain in counts.items():
            if len(counts)>2:continue
            boost=(50 if gain==3 else 20)//len(counts)
            side[j].append((terms,boost))
    return key,side

class Network:
    floor=92
    def __init__(self):
        self.c=c=V15()
        self.names=c.names
        self.key,self.side=train(c)
        self.dec=fit()
        self.rules=[]
        self.rules.append(('intro',['introduce yourself','who are you !satoshi !bitcoin',
                    'what are you !bitcoin','your name !bitcoin','who sat0shi','what sat0shi',
                    'your model','describe yourself','your purpose','about yourself']))
        c.adapter.resolve(lambda name,*clauses:self.rules.append((name,list(clauses))))
        self.rules.extend([('hash',['pow hash function','header hash function','hashing method']),
            ('pow',['earn right','pow miner !hashcash !hardware !reward !fee !difficulty']),
            ('nonce',['nonce','field tweak','field change']),
            ('header',['header !hash !nonce !merkle !tweak !field']),
            ('interval',['block often !halving !difficulty','block average time','block interval']),
            ('fee',['fee calculate','fee input output']),
            ('lost',['lost key','key vanishe','lose key']),
            ('p2p',['peer peer','p2p network !research']),
            ('banks',['money trust','bank trust']),
            ('hash',['hash method','hash function']),
            ('identity',['legal name','real name']),
            ('gavin',['repository','took charge']),('hashcash',['inspired pow','hashcash']),
            ('halving',['halving !first','cut issuance','cut half']),
            ('genhash',['hash height zero','genesis hash','hash block zero']),
            ('wallet',['software key','wallet software']),
            ('purpose',['@unknown bitcoin work !mining !pow !transaction !payment !key !wallet !block !fee',
                        '@seed bitcoin explain words !phrase !recover !seed !key']),
            ('unknown',['weather','recipe','price today','forecast price','joke','football','movie','poem','capital country','tomorrow price'])])
        self.raw=c.adapter.words
        m=c.adapter.m
        self.bias=np.asarray(m['bias'][:K],dtype=int)
        self.linear=[[] for j in range(K)]
        for w,row in zip(m['vocab'],m['rows']):
            for j,v in row:self.linear[j].append((w,v))
    def flags(self,q):
        old=active(self.raw,q)
        extra={self.key(w) for w in words(q) if w not in self.raw}
        return old|extra
    def dense(self,q,bank=True):
        c=self.c; i=c.route(q); flags=self.flags(q)
        x=np.array([bool(flags.intersection(c.adapter.m['vocab'][h] for h in g)) for g in c.flags],dtype=int)
        w=2*np.unpackbits(c.weights[i],axis=1,bitorder='little').astype(int)-1
        z=self.bias.copy()
        for j in range(K):
            z[j]+=sum(v for f,v in self.linear[j] if f in flags)
            z[j]+=sum(v for term,v in self.side[j] if flags.issuperset(term))
        z=2*z+(w@(2*x-1) if bank else 0)
        a=int(z.argmax())
        if z[a]<self.floor or z[a]-sorted(z)[-2]<3:a=self.names.index('unknown')
        def test(f):
            if f[0]=='@':return self.names[a]==f[1:]
            if f[0]=='!':return f[1:] not in flags
            return f in flags
        for name,conditions in self.rules:
            if any(all(test(f) for f in s.split()) for s in conditions):a=self.names.index(name)
        ids=predict(self.dec,a,flags)
        return a,ids,render(c.labels,ids)
