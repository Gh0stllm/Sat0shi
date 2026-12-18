"""Check route reachability, old program identity and independent archive recovery."""
from model15 import V15,OUT,HERE,base,H,check,build,trace
from generate import decode_trace,lexicon
from learn import render
from wire_auth import push
from ask import GUARD
from recipe import pack
import json

def run():
    model=V15()
    core=json.loads((OUT/'core.json').read_bytes())
    check(core['model']==model.pin.hex(),'model identity')
    check(build()==(HERE.parent/'regtest/generator.tapscript').read_bytes(),'changed v12')
    prompts=json.loads((OUT/'reps.json').read_bytes())
    check(len(prompts)==len(model.order),'coverage')
    for i,q in enumerate(prompts):
        check(model.route(q)==i,'missing route '+str(i))
    print('Python router representatives',len(prompts),flush=True)
    # Reconstruct each script and check that its embedded vocabulary and
    # execution alone suffice to render the stored output after authorization.
    pub=bytes.fromhex(core['pub'])
    for row in core['rows']:
        q=row['q']
        script=model.leaf(pub,q)
        prefix=push(pub)+GUARD
        display=len(prefix)+2+2*len(q)+34
        labels=lexicon(script[display:])
        ids=decode_trace(trace(script[len(prefix):])[0],labels)
        check(ids==row['ids'] and render(labels,ids)==row['answer'],'standalone reader')
    archive=json.loads((OUT/'recipe.json').read_bytes())
    check(H(pack()).hex()==archive['sha256'],'recipe digest')
    import zipfile,io
    with zipfile.ZipFile(io.BytesIO(pack())) as z:
        for path in z.namelist():
            check(z.read(path)==(OUT/'reconstructed'/path).read_bytes(),'recipe input changed')
    training=json.loads((OUT/'training.json').read_bytes())
    rebuilt=OUT/'reconstructed/v15/local-data'
    for key,digest in training['hashes'].items():
        check(H((rebuilt/key).read_bytes()).hex()==digest,'different CPU artifact')
    archive.update(cpu_reconstructed=sorted(training['hashes']),router_representatives=len(prompts),
                   vocabulary_replays=len(core['rows']))
    (OUT/'results/recipe.json').write_text(json.dumps(archive,indent=2)+'\n')
    print('passed',archive)
if __name__=='__main__':run()
