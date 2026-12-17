"""Check the shipped binary, compare decoder implementations and total up held-out grades."""
from generate import *
from learn import predict,corpus
import statistics
from inscribe import quote
from ask import PIN
from compile_script import emitter

def contexts(qs):
    prefix,words=build(probe=True)
    flags=[set() for q in qs];topics=[]
    for start in range(0,len(words),20):
        part=words[start:start+20]
        b,op,_,num,pick,drop=emitter()
        pick(len(words));op(0x8b)
        for pos in range(start,start+len(part)):
            op(0x76,0x93);pick(pos+1);op(0x93)
        op(0x6b);drop(len(words)+1);op(0x6c)
        for j,n in enumerate(trace(prefix+bytes(b),qs)):
            number=int(n)
            topic=(number>>len(part))-1
            if start==0:topics.append(topic)
            check(topic==topics[j],'topic mismatch')
            flags[j].update(word for k,word in enumerate(reversed(part)) if number&(1<<k))
    return list(zip(topics,flags))

def main():
    check(H((ROOT/'blind.json').read_bytes()).hex()=='f2629d79122317059390e48b5b9888b95f107ba9fcb217da6cdfbd395f0dea79','test set')
    stats={}
    code=build(stats=stats);model=fit()
    check(H(code).hex()==PIN and code==(ROOT/'generator.tapscript').read_bytes(),'pin')
    check(read('decoder.json')==model and [p['labels'] for p in model['phases']]==lexicon(code),'model')
    rows=read('evidence/verified.json')['questions'];qs=read('probes.json')
    check([r['question'] for r in rows]==qs,'fixture')
    samples={' '.join(v) for v in corpus()[1].values()}
    old={answer for _,a,b,*_ in read()['topics'] for answer in (a,a+' '+b)}
    old.update(read('english.json')['fixed'][k] for k in ('intro','other'))
    check(len(old)==200,'catalog')
    for (topic,cues),row in zip(contexts(qs),rows):
        expected=predict(model,topic,cues)
        check(expected==row['ids'] and row['reply']==render(lexicon(code),expected),'wrong decoded sentence')
    metrics=[]
    pairs=read('evidence/pairs.json');baseline=read('evidence/baseline.json')
    grades=read('evidence/grades.json')
    check(len(grades)==len(pairs)==len(qs)-19==24,'grades count')
    for i,(pair,grade) in enumerate(zip(pairs,grades)):
        actual=rows[19+i]['reply']
        check(pair['index']==grade['index']==i and pair['question']==qs[i+19],'mismatched evaluation')
        a,b=('A','B') if pair['A']==actual else ('B','A')
        check(pair[a]==actual and pair[b]==baseline[i+19],'mismatched responses')
        metrics.append(dict(question=pair['question'],kind=pair['type'],answer=actual,prior=pair[b],
            pass_v12=grade[a],pass_wordgen=grade[b],reason=grade['reason']))
    scored={}
    for k in ('all','bitcoin','unrelated'):
        selected=[s for s in metrics if k=='all' or s['kind']==k]
        scored[k]=dict(tested=len(selected),passed=sum(t['pass_v12'] for t in selected),prior_passed=sum(t['pass_wordgen'] for t in selected))
    def summarize(group):
        texts=[r['reply'] for r in group]
        lengths=[len(s.split()) for s in texts]
        return dict(count=len(group),min_words=min(lengths),median_words=statistics.median(lengths),max_words=max(lengths),
                    outside_training_pairs=sum(t not in samples for t in texts),outside_old_catalog=sum(t not in old for t in texts),
                    unique_replies=len(set(texts)))
    summary=dict(program_sha256=PIN,decoder=evaluate(model),program_bytes=len(code),parts=stats,
        verified_count=len(rows),ids_matched=sum(len(seq) for r in rows for seq in r['ids']),
        transactions_byte_range=[f(r['total_bytes'] for r in rows) for f in (min,max)],
        vbytes_range=[f(r['total_vB'] for r in rows) for f in (min,max)],
        with_inscription_quotes_byte_range=[f(quote(q.encode(),code)['bytes'] for q in qs) for f in (min,max)],
        answers=summarize(rows),held_out_answers=summarize(rows[19:]),held_out_grades=scored,details=metrics)
    print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
