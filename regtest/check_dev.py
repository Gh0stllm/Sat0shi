from generate import *
import csv,re
def check_dev():
    qs=read('comparison/probes.json')
    script=build();labels=lexicon(script)
    for q,line in zip(qs,trace(script,qs)):
        print(q,render(labels,decode_trace(line,labels)))
    for group in ('examples','challenge'):
        data=list(csv.DictReader((ROOT/('comparison/'+group+'-results.csv')).open()))
        data=[d for d in data if 0<len(d['question'])<=96 and len(re.findall('[A-Za-z0-9]+',d['question']))<=14 and not re.search('[A-Za-z0-9]{16}',d['question'])]
        model=fit()
        firsts={}
        import itertools
        for i,t in enumerate(model['topics']):
            tags=[c for c0,c in __import__('learn').corpus()[1] if t==c0 and c]
            for f in itertools.product(*[(0,1)]*len(tags)):
                parts=__import__('learn').predict(model,i,{c for c,b in zip(tags,f) if b})
                firsts[tuple(parts[0])]=t
        misses=[]
        for d,line in zip(data,trace(script,[x['question'] for x in data])):
            guess=firsts[tuple(decode_trace(line,labels)[0])]
            if {'other':'unknown','self':'intro'}.get(d['expected'],d['expected'])!=guess:misses.append((d['question'],d['expected'],guess))
        print(group,len(data),len(misses),misses)
if __name__=='__main__':check_dev()
