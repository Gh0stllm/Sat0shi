"""Summarize completed measurements. Keep training, local replay and Core distinct."""
from train14 import compact, OUT, K, WIDTH, N, base, digest
from encode14 import read, Model
from statistics import median
import json

def run():
    c=Model()
    core=read('core.json')
    replay=read('replay.json')
    audit=read('audit.json')
    results=core.pop('rows')
    pairs=[json.loads(l) for l in (OUT/'comparison.jsonl').read_text().splitlines()]
    assert len(pairs)==287
    assert audit['verified_scripts']==core['leaf_count']==N
    assert audit['checked_logits']==N*K and N*K*WIDTH==c.stats['binary_weights']
    assert sum(x[2] for x in core['blocks'])==len(results)==len(replay)==1215
    assert core['verified_nodes']==2 and core['wrong_routes']==base.BINS and len(core['rejected'])==23
    assert len({r['txid'] for r in results})==len(results)
    assert {c.parent(r['expert']) for r in results}==set(range(base.BINS))
    for n,(r,row) in enumerate(zip(results,replay)):
        assert row[:2]==[n,r['q']] and r['expert']==c.select(r['q'])
        if 'answer' in r:assert row[2:]==[r['answer'],r['ids']]
        if base.BINS<=n<base.BINS+188:
            assert pairs[n-base.BINS]['v14']==row[2] and pairs[n-base.BINS]['q']==r['q']
    def scores(part):
        return dict(n=len(part),v13=sum(r['topic13']==r['expected'] for r in part),
                    v14=sum(r['topic14']==r['expected'] for r in part),
                    answers_changed=sum(r['v13']!=r['v14'] for r in part))
    def sizes(rows,key):
        vals=[r[key] for r in rows]
        return dict(min=min(vals),median=median(vals),max=max(vals))
    encoding={k:sizes(pairs,k) for k in ('compact','direct')}
    encoding['matched_programs']=len(pairs)
    encoding['overall_saving_pct']=round(100*(1-sum(r['compact'] for r in pairs)/sum(r['direct'] for r in pairs)),3)
    core.update(transactions=len(results),distinct_heads=len({r['expert'] for r in results}),
                raw_bytes=sizes(results,'raw_bytes'),weight=sizes(results,'weight'),
                vbytes=sizes(results,'vbytes'),replayed=len(replay),replay_sha256=digest(replay))
    report=dict(training=c.stats,encoding=encoding,interpreter=audit,regtest=core,
                topic_matching=dict(calibration=scores(pairs[43:89]),original=scores(pairs[89:188]),
                 alternate=scores(pairs[188:]),alternate_clean=scores([r for r in pairs[188:] if not r['overlap']])))
    output=OUT/'results'
    output.mkdir(exist_ok=True)
    (output/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    (output/'comparison.jsonl').write_bytes((OUT/'comparison.jsonl').read_bytes())
    (output/'receipts.tsv').write_text('index\theight\texpert\tweight\ttxid\twtxid\n'+''.join(
        '\t'.join(str(r[k]) for k in ('n','height','expert','weight','txid','wtxid'))+'\n' for r in results))
    print(encoding,report['topic_matching'])
if __name__=='__main__':run()
