"""SAT0SHI v15. Integer specialization, prompt-bound input, regtest only."""
import sys, re, json
from collections import Counter,defaultdict
from pathlib import Path
HERE=Path(__file__).resolve().parent
OUT=HERE/'local-data'
sys.path.insert(0,str(HERE.parent/'v14'))
from encode14 import K, base, compile_slot, emitter, build, NUM, PHRASES, INHIBIT, H, check, np
from generate import trace, decode_trace
from learn import fit, render
from wire_auth import push
from ask import leaf_for, GUARD

N=524288
D=40
PIN='15bb377e884539827c4af1ebafbd902496d45e00bd55ff4f6de7eff574125184'
ROUTER='421787c974be8584d390c597872d0bd7ca940ddf5578f5b4c4388d3fbf3ab316'
def active(words,q):
    base.features(q)  # enforce original limits
    raw={words.get(w,'') for w in re.findall('[a-z0-9]+',q.lower())}-{''}
    result=raw.copy()
    for w,cues in PHRASES.items():
        if any(raw.issuperset(s.split()) for s in cues):result.add(w)
    for w,cues in INHIBIT.items():
        if any(raw.issuperset(s.split()) for s in cues):result.discard(w)
    return result

IGNORE=set('a an the what is are was were with for this that it do does did why who where how can your about by in and or has which of on my to from i as up out be gets bitcoin satoshi btc actually at me before after'.split())

class Lexical:
    def prepare(self,m):
        words=base.WORDS.copy()
        seeds=[]
        for path in (base.ROOT/'seeds.txt',HERE/'training.txt'):
            for line in path.read_text().splitlines():
                topic,*qs=line.split('|')
                seeds.extend((base.TOPICS.index(topic),re.findall('[a-z0-9]+',q)) for q in qs)
        # Keep original feature IDs and the exact v14 router semantics.
        # Extra words only provide evidence to the shared classifier.
        freq=Counter(t for _,q in seeds for t in q if t not in IGNORE and t not in words and len(t)<=15)
        for w,_ in freq.most_common():
            if w.endswith('s') and w[:-1] in words and words[w[:-1]] not in base.VOCAB:
                words[w]=words[w[:-1]]
            elif len(set(words.values()))<813:
                words[w]=w
        for token in sorted(set(words.values())-set(m['vocab'])):
            m['vocab'].append(token)
            m['rows'].append([])
        self.words=words
        counts=defaultdict(Counter)
        for j,terms in seeds:
            for x in sorted({words[t] for t in terms if t in words}-IGNORE):
                counts[x][j]+=1
        rows=[]
        for x,old in zip(m['vocab'],m['rows']):
            # Prune weak legacy coefficients and the unused detail column.
            col={j:round(w*.55) for j,w in old if j<K and abs(w)>=18}
            df=len(counts[x])
            if 0<df<=10:
                for j,n in counts[x].items():
                    gain=(32 if df==1 else 22 if df<=3 else 12 if df<=6 else 6)
                    col[j]=col.get(j,0)+gain*min(n+1,5)//2
            rows.append(sorted((j,w) for j,w in col.items() if w))
        m.update(rows=rows,margin=3,floor=32,bias=[round(b*.25) for b in m['bias']])
        self.m=m
        return m,words

    def resolve(self,rule):
        # High-specificity concepts override their broader parent.
        for topic,terms in [
            ('purpose',['@unknown what bitcoin !satoshi !when !who !key !wallet !block !payment']),
            ('identity',['satoshi who !create !write !send !paper !first !receive !pay !release !last !announce !code !developer','satoshi identity']),
            ('mining',['@pool mining !pool !reward !miner !difficulty !halving !power !hashrate !fee !block','miner include','miner produce']),
            ('wallet',['wallet control !attack','wallet own','wallet create','wallet sign !private','app key']),
            ('private',['private key !lost !backup !seed !share','private signature']),
            ('public',['public key !private']),
            ('pool',['mining pool','miner split','miner together']),
            ('rewards',['miner earn !split !together','miner fee !include']),
            ('node',['node signature','node verify !spv','node rule']),
            ('pow',['pow !hashcash !pos !attack !difficulty']),
            ('coinjoin',['coinjoin']),
            ('halving',['halving !first','cut half']),
            ('coinbase',['first transaction block !genesis !receive']),
            ('genesis',['first block !reward !hash !headline !message !transaction !pay !subsidy !newspaper']),
            ('dust',['dust','tiny output']),
            ('utxo',['utxo','unspent output']),
            ('inscription',['ordinals','image bitcoin']),
            ('hashcash',['hashcash','adam pow']),
            ('mempool',['pending wait !fee','@node transaction wait']),
            ('identity',['alias satoshi','alias creator']),
            ('coinjoin',['combine input privacy','mix transaction','joint transaction']),
            ('reorg',['@intro branch']),
            ('double',['@intro spend twice','doublespend !node']),
            ('difficulty',['@intro hard block']),
            ('transaction',['@regtest payment !test !local']),
            ('hashrate',['hashrate !attack']),
            ('genhash',['height hash 0','first block hash']),
            ('merkle',['merkle']),
            ('halving',['cut reward','halving !first']),
            ('author',['creator name !alias !identity']),
            ('unknown',['@change !transaction !coin !output !wallet !payment !bitcoin !address !input !spend',
                        '@pending !payment !bitcoin !transaction !block !pending !fee !wallet',
                        '@attack !attack !hashrate !power !51 !bitcoin !miner !network']),
            ('chainwork',['chainwork','competing blockchain']),
            ('unknown',['heart','poem','movie','music','food chain','road block','bike chain','thunder','weather','market today','mother','father','sister',
                 'today usd','profitable','recommend','homework','recipe','football','medicine','joke',
                 'movie','invest','favorite','will hash','birth','worth today'])]:
            rule(topic,*terms)

def hidden(groups,depths):
    code,op,_,num,pick,_=emitter()
    for above,group in enumerate(reversed(groups)):
        for n,i in enumerate(group):
            pick(depths[i]+above+int(n>0))
            if n:op(0x9b)
    num(0)
    for i in range(D):pick(i+1);op(0x93)
    return bytes(code)

def lookup(pos,above):
    pieces=[]
    for d in pos:
        b,op,_,_,pick,_=emitter()
        pick(d+above+1)
        pieces.append(bytes(b))
    return pieces

class V15:
    def __init__(self):
        for file,pin in [('weights.bin',PIN),('router.json',ROUTER)]:
            check(H((OUT/file).read_bytes()).hex()==pin,'trained artifact mismatch')
        self.weights=np.memmap(OUT/'weights.bin',dtype='u1',mode='r',shape=(N,K,D//8))
        meta=json.loads((OUT/'router.json').read_bytes())
        self.nodes=dict(meta['nodes'])
        self.order=meta['order']
        self.indices={j:i for i,j in enumerate(self.order)}
        self.flags=meta['flags']
        self.adapter=Lexical()
        self.slots=[]
        pos=[None]*(D+1)
        self.stats={}
        self.code=build(slots=self.slots,cache=pos,stats=self.stats,adapter=self.adapter)
        self.end=sum(list(self.stats.values())[:6])
        self.labels=[p['labels'] for p in fit()['phases']]
        self.names=fit()['topics']
        m=self.adapter.m
        self.count=len(set(self.adapter.words.values()))+len((set(PHRASES)|set(INHIBIT))&set(m['vocab']))+2+len(pos)
        self.picks={a:lookup(pos,a) for a in (3,4)}
        check(self.adapter.words==meta['words'] and m['vocab']==meta['vocab'],'dictionary drift')
        self.ids={w:i for i,w in enumerate(m['vocab'])}
        self.hidden=hidden(self.flags,self.slots[0][3])
        self.pin=H(base.compact([15,PIN,ROUTER,D,H(self.code).hex(),pos,self.slots[0][3],
                  H(self.hidden).hex(),H(Path(__file__).read_bytes()).hex()]))
    def path(self,i):
        j=self.order[i]
        for s in range(j.bit_length()-2,-1,-1):
            yield self.nodes[j>>(s+1)],(j>>s)&1
    def route(self,q):
        active_ids={self.ids[w] for w in active(self.adapter.words,q)}
        j=1
        while j in self.nodes:j=2*j+int(not active_ids.isdisjoint(self.nodes[j]))
        return self.indices[j]
    def head(self,row,above):
        # Row contains 40 signs. Center at 1/2, compute 2*sum(w_i*x_i)-sum(w_i).
        # Use the cheaper polarity for the OP_PICKs. Exact integer formula.
        total,*picks=self.picks[above]
        ones=int(row.sum())
        inv=ones>D//2
        terms=b''.join(p+b'\x93' for p,v in zip(picks,row) if bool(v)!=inv)
        val=b'\x00'+terms+b'\x76\x93'+total+b'\x94'
        if inv:val+=b'\x8f'
        return val+b'\x76\x93'+NUM[D-2*ones]+b'\x93\x93'
    def program(self,i,probe=False,ablate=False):
        weights=np.unpackbits(self.weights[i],axis=1,bitorder='little')
        start,_,_,depths=self.slots[0]
        guard=compile_slot(-1,0,depths,self.path(i),{},True)
        parts=[self.code[:start],guard,self.hidden]
        for stop,j,above,_ in self.slots[1:]:
            if 0<=j<K and not ablate:
                parts.extend((self.code[start:stop],self.head(weights[j],above)))
                start=stop
        if probe:
            parts.extend((self.code[start:self.end],b'\x8b\x6b'+b'\x6d'*(self.count//2)+b'\x75'*(self.count%2)+b'\x6c'))
        else:parts.append(self.code[start:])
        return b''.join(parts)
    def leaf(self,pub,q,route=None):
        program=self.program(self.route(q) if route is None else route)
        return leaf_for(pub,q.encode('ascii'),push(self.pin)+b'\x75'+program)
    def read(self,pub,leaf):
        prefix=push(pub)+GUARD+b'\0\0'
        check(leaf.startswith(prefix),'authorization')
        pos=len(prefix);chars=bytearray()
        while leaf[pos]==1 and len(chars)<96:
            chars.append(leaf[pos+1]);pos+=2
        q=chars.decode('ascii')
        check(leaf==self.leaf(pub,q),'noncanonical prompt or model')
        ids=decode_trace(trace(leaf[len(prefix)-2:])[0],self.labels)
        return q,ids,render(self.labels,ids)

if __name__=='__main__':
    c=V15()
    print(c.pin.hex(),c.stats,c.count,len(c.adapter.words))
    for q in ['Who are you?','What is Bitcoin mining?','Describe a transaction fee']:
        print(len(c.leaf(bytes(32),q)),c.read(bytes(32),c.leaf(bytes(32),q))[-1])
