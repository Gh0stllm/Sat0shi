"""Share the B300 word scores across longer histories with a local n-gram mask."""
from collections import defaultdict
from fit import contexts

def extend(group,corpus,order=3):
    name,features,labels,rows=group
    assert [name,features]==corpus[:2]
    samples=corpus[2]
    keys,_,_=contexts(samples)
    assert [k[-1] if k else '' for k in keys]==labels
    if len(keys[1])>=order:return group
    allowed=defaultdict(set)
    for q,flags,tokens in samples:
        ctx=('',)*order
        for word in tokens+['']:
            allowed[ctx].add(word)
            ctx=ctx[1:]+(word,)
    states=[None,('',)*order,None]
    table=[[],[],[]]
    for i,ctx in enumerate(states):
        if ctx is None:continue
        old=keys.index(ctx[-len(keys[1]):])
        for dest,b,weights in rows[old]:
            word=labels[dest]
            if word not in allowed[ctx]:continue
            nxt=ctx[1:]+(word,)
            if word and nxt not in states:
                states.append(nxt);table.append([])
            table[i].append([states.index(nxt) if word else 0,b,weights])
        assert table[i],(name,ctx)
    return name,features,[k[-1] if k else '' for k in states],table

def adapt(model,path,gain=30):
    from network import words,STOP
    rows=defaultdict(set)
    for line in path.read_text().splitlines():
        name,*terms=line.split('|')
        for phrase in terms:
            t=tuple(sorted(set(map(model.key,words(phrase)))))
            if t and not set(t)<=STOP:rows[t].add(model.names.index(name))
    for t,indices in rows.items():
        if len(indices)!=1:continue
        j,=indices
        if t not in {u for u,_ in model.side[j]}:
            model.side[j].append((t,gain))
