"""Re-run the previous six-step WordGen script on the same prompts locally."""
import json, subprocess, os, random
from generate import ROOT,read
from wire import H
from wire_auth import check
def main():
    old=ROOT/'comparison'
    qs=read('probes.json')
    script=old/'wordgen.tapscript'
    code=script.read_bytes()
    check(H(code).hex()=='731b38095d0d69a47070f91669fed8addcdd981789ddd241357e3fb8c1e55d84','old script')
    from wire_auth import take
    labels=json.loads(take(code,2)[0])
    inp=''.join('- - '+' '.join(f'{x:02x}' for x in q.encode('ascii'))+'\n' for q in qs)
    p=subprocess.run([str(ROOT/'trace'),str(script),'1'],input=inp,capture_output=True,text=True,env=dict(os.environ,SAT0SHI_ID_TRACE='1'),timeout=60,check=True)
    check(len(p.stdout.splitlines())==len(qs) and all(x.startswith('1 0 ') for x in p.stdout.splitlines()),'old script failed')
    output=[]
    for n in map(int,p.stderr.splitlines()):
        check(n>>30==1,'old token encoding')
        ids=[(n>>(5*i))&31 for i in reversed(range(6))]
        words=[labels[i-1] for i in ids if i]
        output.append(' '.join(w.capitalize() if not j or w in {'bitcoin','satoshi','nakamoto'} else w for j,w in enumerate(words))+('.' if 0 in ids else '…'))
    check(len(output)==len(qs) and output[:19]==[v['reply'] for v in read('comparison/prior.json')['questions']],'old outputs')
    (ROOT/'evidence/baseline.json').write_text(json.dumps(output,indent=2)+'\n')
    rng=random.Random(302011)
    mix=[]
    for i,(old,new,blind) in enumerate(zip(output[19:],read('evidence/verified.json')['questions'][19:],read('blind.json'))):
        check(blind['question']==new['question'],'question')
        a,b=(new['reply'],old) if rng.randrange(2) else (old,new['reply'])
        mix.append(dict(index=i,A=a,B=b,**blind))
    (ROOT/'evidence/pairs.json').write_text(json.dumps(mix,indent=2)+'\n')
if __name__=='__main__':main()
