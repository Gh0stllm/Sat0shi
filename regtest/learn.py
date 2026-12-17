"""Learn prompt-conditioned word transitions for two phases of discourse."""
from collections import Counter,defaultdict
from itertools import product
import json,re
from compile_script import read,ROOT
from wire_auth import check

SLOTS=24  # includes first mandatory END and optional END padding
END=0
START=1

def corpus():
    data={(k,''):(a,b) for k,a,b,*_ in read()['topics']}
    for line in (ROOT/'examples.txt').read_text().splitlines():
        if not line or line.startswith('#'):continue
        topic,cue,a,b=line.split('|')
        if cue:check((topic,cue) not in data,'duplicate')
        pair=[a,b]
        for i,text in enumerate(pair):
            if text=='-':pair[i]=data[topic,''][i]
        data[topic,cue]=tuple(pair)
    names=list(dict.fromkeys(topic for topic,_ in data))
    return names,data

def words(text):
    # A second occurrence needs a different state so that repeated words
    # such as "the" can have different successors without creating a loop.
    seen=Counter()
    for word in text.split():
        seen[word]+=1
        yield (word,seen[word])

def align(base,example,existing):
    # Only share the unchanged prefix and suffix within a topic. A shared
    # interior word could otherwise jump back to a different continuation.
    b=list(words(base))
    w=example.split()
    if w==base.split():return b
    left=right=0
    while left<min(len(b),len(w)) and b[left][0]==w[left]:left+=1
    while right<min(len(b),len(w))-left and b[-1-right][0]==w[-1-right]:right+=1

    middle=[]
    for word in w[left:len(w)-right]:
        existing[word]+=1
        middle.append((word,existing[word]))
    return b[:left]+middle+b[len(b)-right:]

def fit():
    names,data=corpus()
    phases=[]
    for phase in range(2):
        def normalize(text):
            return re.sub(r'^(Miners|Nodes|Wallets) ',lambda m:m[0].lower(),text)
        extra={topic:Counter(normalize(data[topic,''][phase]).split()) for topic in names}
        sequences={(names.index(topic),tag):align(normalize(data[topic,''][phase]),normalize(pair[phase]),extra[topic]) for (topic,tag),pair in data.items()}
        counts=Counter(state for seq in sequences.values() for state in seq)
        states=sorted(counts,key=lambda s:(-counts[s],s))
        ids={w:i+2 for i,w in enumerate(states)}
        labels=['','']+[s[0] for s in states]
        counts=defaultdict(lambda:defaultdict(dict))
        for (topic,cue),seq in sequences.items():
            check(len(seq)<SLOTS,'too long')
            tokens=[ids[t] for t in seq]
            for source,dest in zip([START]+tokens,tokens+[END]):
                counts[source][topic][cue]=dest
        # Maximum-likelihood bigram, with sparse exceptions conditioned on
        # topic and visible cues; the base observation wins ties.
        table=[[END,[]]]
        for state in range(1,len(labels)):
            observations=counts[state]
            default=Counter(row.get('',next(iter(row.values()))) for row in observations.values()).most_common(1)[0][0]
            rules=[]
            for topic,row in sorted(observations.items()):
                nxt=row.get('',next(iter(row.values())))
                priority=['signature','include','payment','sign','create','verify','how','why','full','miner','bitcoin']
                overrides=[[w,t] for w,t in row.items() if w and t!=nxt]
                overrides.sort(key=lambda x:priority.index(x[0]) if x[0] in priority else 7)
                if nxt!=default or overrides:rules.append([topic,nxt,overrides])
            table.append([default,rules])
        phases.append(dict(labels=labels,table=table))
    return dict(topics=names,phases=phases,slots=SLOTS)

def path(bank,topic,flags,force=None):
    result=[]
    state=START
    for step in range(SLOTS):
        nxt,rules=bank['table'][state]
        for t,base,extras in rules:
            if t==topic:
                nxt=next((v for w,v in extras if w in flags),base)
                break
        state=force[1] if force and force[0]==step else nxt
        result.append(state)
    check(result[-1]==END,'nontermination '+str((topic,flags)))
    return result

def render(labels,seq):
    text=[' '.join(labels[i][token] for token in part if token) for i,part in enumerate(seq)]
    return ' '.join(s[0].upper()+s[1:] for s in text)

def predict(model,topic,flags):
    return [path(p,topic,flags) for p in model['phases']]

def evaluate(model):
    names,data=corpus()
    labels=[p['labels'] for p in model['phases']]
    for (name,tag),target in data.items():
        seq=predict(model,names.index(name),{tag})
        text=render(labels,seq)
        check(text==' '.join(target),'bad training match '+name+' '+tag+' '+text)
    unique=set(); used=set();total=0; longest=0
    for i,name in enumerate(names):
        features=sorted({tag for t,tag in data if tag and t==name})
        for states in product([False,True],repeat=len(features)):
            cues={w for w,on in zip(features,states) if on}
            seq=predict(model,i,cues);text=render(labels,seq)
            unique.add(text);used.update(text.split())
            longest=max(longest,len(text.split()));total+=1
    return dict(training_pairs=len(data),topic_contexts=len(names),context_combinations=total,
                combinations_distinct=len(unique),max_words=longest,
                word_forms=len({w.lower().strip('.,!?()“”') for w in used}),
                table_sizes=[len(column) for column in labels])

if __name__=='__main__':
    model=fit()
    print(evaluate(model))
    (ROOT/'decoder.json').write_text(json.dumps(model,separators=(',',':'))+'\n')
