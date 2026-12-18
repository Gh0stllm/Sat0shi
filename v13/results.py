"""Cross-check the trained model, the mined replay and the saved blind grades."""
from training import ROOT,OUT,BINS,compact,digest,features,route
from compiler import Bank,Compiler
from statistics import median
import json

def read(name):
    return json.loads((OUT/(name+'.json')).read_bytes())

def results():
    c=Compiler()
    run=read('regtest')
    t=read('training')
    bank=Bank(c,bytes.fromhex(run['public_key']))
    assert bank.root.hex()==run['root'] and bank.spk.hex()==run['output_script']
    txs=run['questions']
    assert len(txs)==sum(n for h,tip,n in run['blocks'])==1215
    assert {r['expert'] for r in txs}==set(range(BINS))
    assert len({r['txid'] for r in txs})==len(txs)
    assert run['wrong_experts_rejected']==BINS and len(run['rejected'])==18
    assert run['nodes_verified']==2 and run['answer_inputs']==run['responder_transactions']==0
    for r in txs:
        assert route(c.tree,features(r['question']))==r['expert']
    answers=read('answers')
    assert len(answers)==43+46+99
    for a,r in zip(answers,txs[BINS:]):
        assert a['q']==r['question'] and a['v13']==r['answer'] and a['expert']==r['expert']
    dev,final=answers[43:89],answers[89:]
    grades=[json.loads(l) for l in (ROOT/'grading.jsonl').read_text().splitlines()]
    assert len(grades)==len(final)==99
    for i,(g,r) in enumerate(zip(grades,final)):
        assert g['id']==i and g['q']==r['q']
        assert g['answer_pair_sha256']==digest([r['v12'],r['v13']])
        assert g['v12']==g['v13'] or r['v12']!=r['v13']
    def topics(part):
        return {key:sum(r['expected']==r[key] for r in part)
                for key in ('topic12','unclamped','calibration_only','topic13')}
    raw=[r['raw_bytes'] for r in txs]
    summary=dict(training=t,regtest={k:v for k,v in run.items() if k!='questions'},
        mined=len(txs),raw_bytes=[min(raw),median(raw),max(raw)],max_weight=max(r['weight'] for r in txs),
        calibration_set_46=topics(dev),final_99=topics(final),
        final_97_unseen_vectors=topics([r for r in final if not r['overlap']]),
        different_answers=sum(r['v12']!=r['v13'] for r in final),
        automated_grades={key:[sum(g[key] for g in grades),sum(g[key] for g,r in zip(grades,final) if not r['overlap'])]
                           for key in ('v12','v13')},capacity=read('capacity'))
    assert len([r for r in final if not r['overlap']])==97
    path=OUT/'results'
    path.mkdir(exist_ok=True)
    (path/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    (path/'comparison.jsonl').write_bytes(b''.join(compact(r)+b'\n' for r in answers))
    (path/'receipts.tsv').write_text('index\theight\texpert\tweight\ttxid\twtxid\n'+''.join(
        '\t'.join(str(r[k]) for k in ('n','height','expert','weight','txid','wtxid'))+'\n' for r in txs))
    print('Verified root, receipts, answers and grade hashes.', summary['automated_grades'])
if __name__=='__main__':results()
