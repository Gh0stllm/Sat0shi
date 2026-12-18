"""Load a verified local SAT0SHI adapter for text generation on CUDA."""
from pathlib import Path
import argparse,hashlib,json
ROOT=Path(__file__).resolve().parent

def locate(name):
    expected=json.loads((ROOT/'evidence/training.json').read_text())['checkpoints'][name]
    for directory in [ROOT/'local-data',ROOT/'local-data/out']:
        p=directory/(name+'.safetensors')
        if p.exists() and hashlib.sha256(p.read_bytes()).hexdigest()==expected:return p
    raise FileNotFoundError('Supply the matching local '+name+' adapter in local-data')

def ask(name,text):
    path=locate(name)
    from train18 import torch,build,restore,MODEL
    from tokenizers import Tokenizer
    from data18 import prompt
    if '<|' in text:raise ValueError('Reserved control token')
    torch.cuda.set_device(0)
    m=build()
    restore(m,path)
    m.eval()
    t=Tokenizer.from_file(str(MODEL/'tokenizer.json'))
    ids=t.encode(prompt(text),add_special_tokens=False).ids
    if len(ids)>2048:raise ValueError('Prompt too long for this example')
    x=torch.tensor([ids],device='cuda')
    with torch.inference_mode():
        y=m.generate(input_ids=x,attention_mask=torch.ones_like(x),do_sample=False,max_new_tokens=256,
                     eos_token_id=t.token_to_id('<|im_end|>'),pad_token_id=t.token_to_id('<|endoftext|>'))
    print(t.decode(y[0,len(ids):].tolist(),skip_special_tokens=True))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('question')
    p.add_argument('--adapter',choices=['best','final'],default='best')
    a=p.parse_args()
    ask(a.adapter,a.question)
