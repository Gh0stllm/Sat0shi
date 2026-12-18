"""Greedy sequence distillation. Run the two halves on separate GPUs."""
import hashlib,json,os,re,sys,time,unicodedata
from pathlib import Path
from tokenizers import Tokenizer
from train18 import build,restore,torch,OUT,HOME,MODEL
from data18 import prompt

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def plain(s):
    s=s.strip().translate(str.maketrans({'’':"'",'“':'"','”':'"','—':'-','–':'-','°':' degrees ','×':' times ','π':'pi','²':' squared','³':' cubed','√':'sqrt '}))
    return ' '.join(s.replace('**','').replace('`','').split())

def eligible(s):
    return (all(c.isascii() or c=='í' for c in s) and 2<=len(s.split())<=36 and len(s)<=260 and
            not any(x in s for x in ('<|','http','<think','</think','###','As an AI','<script')) and
            s[-1] not in ',;:-')

def generate(rank,tag):
    torch.cuda.set_device(rank)
    torch.manual_seed(18)
    checkpoint=OUT/(tag+'.safetensors')
    fingerprint=digest(checkpoint)
    model=build()
    restore(model,checkpoint)
    model.eval()
    vocab=Tokenizer.from_file(str(MODEL/'tokenizer.json'))
    eos=vocab.token_to_id('<|im_end|>')
    pad=vocab.token_to_id('<|endoftext|>')
    assert pad is not None
    corpus=json.loads((HOME/'requests.json').read_text())
    tasks=[]
    for j,(name,_,rows) in enumerate(corpus):
        if name in ['unknown','ambiguous','intro']:continue
        for k,(q,_,reference) in enumerate(rows):
            text='You are a tutor. Teach the concept clearly to a beginner. '
            if name=='general92':
                text+='Reference: Thiruvananthapuram, also known as Trivandrum, is the capital city of Kerala. '

            if reference:text+='Use only this reference and preserve its facts. '+ ' '.join(reference)+'\n'
            text+='Question: '+q+'\nExplain your answer in one short complete sentence of 8 to 16 words. Mention the subject. Answer in English, without markdown.'
            tasks.append((j,k,vocab.encode(prompt(text),add_special_tokens=False).ids))
    tasks=sorted(tasks,key=lambda x:len(x[-1]))[rank::2]
    dest=OUT/(tag+str(rank)+'.jsonl')
    start=time.monotonic()
    with dest.open('w') as f,torch.inference_mode():
        for i in range(0,len(tasks),32):
            batch=tasks[i:i+32]
            width=max(len(x[-1]) for x in batch)
            ids=torch.tensor([[pad]*(width-len(x))+x for _,_,x in batch],device='cuda')
            mask=ids.ne(pad).long()
            pred=model.generate(input_ids=ids,attention_mask=mask,do_sample=False,
                       max_new_tokens=48,pad_token_id=pad,eos_token_id=eos,use_cache=True)
            for (j,k,_),seq in zip(batch,pred[:,width:].tolist()):
                end=seq.index(eos) if eos in seq else len(seq)
                a=plain(vocab.decode(seq[:end],skip_special_tokens=True))
                row=dict(j=j,k=k,gpu=rank,checkpoint=fingerprint,answer=a,tokens=end,
                         ok=eos in seq and eligible(a))
                f.write(json.dumps(row)+'\n')
            f.flush()
            print('generated',rank,i+len(batch),round(time.monotonic()-start,2),flush=True)
    assert fingerprint==digest(checkpoint)

def assemble(tag):
    import fit
    corpus=json.loads((HOME/'requests.json').read_text())
    fingerprint=digest(OUT/(tag+'.safetensors'))
    outputs={}
    for rank in [0,1]:
        for line in (OUT/(tag+str(rank)+'.jsonl')).read_text().splitlines():
            o=json.loads(line);key=(o['j'],o['k'])
            assert key not in outputs and o['checkpoint']==fingerprint and rank==o['gpu']
            o['ok']=o['tokens']<48 and eligible(o['answer'])
            outputs[key]=o
    kept=0
    for j,(name,_,rows) in enumerate(corpus):
        if name in ['unknown','ambiguous','intro']:continue
        for k,row in enumerate(rows):
            o=outputs[j,k]
            if o['ok']:
                row[-1]=o['answer'].split();kept+=1
        if all(not row[-1] for row in rows):
            for k,row in enumerate(rows):
                answer=outputs[j,k]['answer']
                if eligible('Answer '+answer) and outputs[j,k]['tokens']<48 and answer.strip():
                    row[-1]=answer.split()
                    kept+=1
            if all(not row[-1] for row in rows):raise ValueError('Missing topic: '+name)
        for row in rows:
            if not row[-1]:row[-1]=next(r[-1] for r in rows if r[-1])
    dest=OUT/(tag+'-student')
    dest.mkdir(exist_ok=True)
    (dest/'corpus.json').write_text(json.dumps(corpus,separators=(',',':'))+'\n')
    fit.ROOT=dest
    fit.train(True)
    stats=dict(checkpoint=fingerprint,generated=len(outputs),accepted=kept,
               generated_tokens=sum(o['tokens'] for o in outputs.values()),
               decoder=digest(dest/'local-data'/'decoder.json'),corpus=digest(dest/'corpus.json'),
               devices=[torch.cuda.get_device_name(i) for i in [0,1]])
    (dest/'distill.json').write_text(json.dumps(stats,indent=2)+'\n')
    print(stats)

if __name__=='__main__':
    if sys.argv[1]=='fit':assemble(sys.argv[2])
    else:generate(int(sys.argv[1]),sys.argv[2])
