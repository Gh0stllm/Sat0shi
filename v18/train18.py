"""Two-rank, response-only LoRA training. No network calls or remote code."""
import os,time,random,json,math,sys
from pathlib import Path
import torch
import torch.distributed as dist
from torch import nn
from torch.nn import functional as F
from safetensors.torch import save_file,load_file
from data18 import HOME,CACHE,MODEL,LENGTH,np
OUT=HOME/'local-data'/'out'
DOMAINS=['coding','general','facts','btc','script']
RANK=16

class Adapter(nn.Module):
    def __init__(self,layer):
        super().__init__()
        self.base=layer
        self.a=nn.Parameter(torch.empty(RANK,layer.in_features,device=layer.weight.device))
        self.b=nn.Parameter(torch.zeros(layer.out_features,RANK,device=layer.weight.device))
        nn.init.kaiming_uniform_(self.a,a=math.sqrt(5))
    def forward(self,x):
        return self.base(x)+F.linear(F.linear(x,self.a.to(x.dtype)),self.b.to(x.dtype))*2

def build():
    from transformers import Qwen3_5ForConditionalGeneration,Qwen3_5ForCausalLM
    loaded=Qwen3_5ForConditionalGeneration.from_pretrained(str(MODEL),local_files_only=True,
               dtype=torch.bfloat16,attn_implementation='sdpa').cuda()
    with torch.device('meta'):
        model=Qwen3_5ForCausalLM(loaded.config.text_config)
    model.model=loaded.model.language_model
    model.lm_head=loaded.lm_head
    del loaded
    assert model.lm_head.weight.data_ptr()==model.model.embed_tokens.weight.data_ptr()
    model.requires_grad_(False)
    for layer in model.model.layers:
        for name in ['gate_proj','up_proj','down_proj']:
            setattr(layer.mlp,name,Adapter(getattr(layer.mlp,name)))
    return model

def mark(model,path):
    state={k:p.detach().float().cpu().contiguous() for k,p in model.named_parameters() if p.requires_grad}
    save_file(state,str(path)+'.tmp')
    Path(str(path)+'.tmp').replace(path)

def restore(model,path):
    checkpoint=load_file(str(path))
    with torch.no_grad():
        for k,p in model.named_parameters():
            if p.requires_grad:p.copy_(checkpoint.pop(k))
    assert not checkpoint

class Sample:
    def __init__(self,rank):
        self.data={};self.index={};self.rank=rank
        self.rand=np.random.default_rng(818+rank)
        self.tally={d:[0,0,0] for d in DOMAINS}
        self.used=set()
    def refresh(self):
        for path in sorted(CACHE.glob('*.json')):
            name=path.stem
            if name in self.data:continue
            d=json.loads(path.read_text())['group']
            self.data[name]=[np.load(CACHE/(name+'-'+s+'.npy'),mmap_mode='r') for s in ['train','test']]
            if len(self.data[name][0]):self.index.setdefault(d,[]).append(name)
    def batch(self,count,test=None):
        if test is not None:
            val=self.data[test][1]
            assert len(val)>0,test
            items=val[np.arange(count)%len(val)]
        else:
            rows=[]
            for d in self.rand.choice(DOMAINS,count,p=[.34,.36,.21,.085,.005]):
                names=self.index[d];name=names[self.rand.integers(len(names))]
                data=self.data[name][0]
                # Split even and odd indices across ranks.
                idx=2*int(self.rand.integers((len(data)-self.rank+1)//2))+self.rank
                row=data[idx];rows.append(row)
                self.used.add((name,idx))
                t=self.tally[d];t[0]+=1;t[1]+=int(row[1]);t[2]+=int(row[1]-row[0])
            items=np.stack(rows)
        n=min(LENGTH,(int(items[:,1].max())+63)//64*64)
        x=torch.as_tensor(items[:,:n+2],device='cuda',dtype=torch.long)
        return x[:,2:],x[:,0],x[:,1]

class Objective(nn.Module):
    def __init__(self,m):
        super().__init__();self.model=m
    def forward(self,tokens,cut,length):
        # No left padding or document packing. Right padding cannot affect prior positions.
        h=self.model.model(input_ids=tokens,use_cache=False).last_hidden_state
        pos=torch.arange(1,tokens.shape[1],device=tokens.device)
        mask=(pos[None,:]>=cut[:,None])&(pos[None,:]<length[:,None])
        target=tokens[:,1:][mask]
        scores=self.model.lm_head(h[:,:-1][mask])
        return F.cross_entropy(scores.float(),target)

def main():
    rank=int(os.environ['LOCAL_RANK'])
    torch.cuda.set_device(rank)
    dist.init_process_group('nccl')
    assert dist.get_world_size()==2
    OUT.mkdir(exist_ok=True,parents=True)
    torch.manual_seed(1818)
    model=build();obj=Objective(model)
    ddp=nn.parallel.DistributedDataParallel(obj,device_ids=[rank],broadcast_buffers=False)
    params=[p for p in model.parameters() if p.requires_grad]
    opt=torch.optim.AdamW(params,lr=1e-4,weight_decay=.01,fused=True)
    sampler=Sample(rank)
    def event(kind,**kw):
        if rank:return
        rec=json.dumps(dict(event=kind,time=time.time(),**kw),allow_nan=False)
        print(rec,flush=True)
        with (OUT/'training.jsonl').open('a') as f:f.write(rec+'\n')
    event('loaded',gpu=torch.cuda.get_device_name(),torch=torch.__version__,ranks=dist.get_world_size(),
          parameters=sum(p.numel() for p in model.parameters()),trainable=sum(p.numel() for p in params))
    for _ in range(600):
        sampler.refresh()
        if len(sampler.index)==5:break
        time.sleep(1)
    assert len(sampler.index)==5
    step=0;elapsed=0.;best=math.inf
    def report(final=False):
        nonlocal best
        model.eval()
        with torch.no_grad():
            vals={}
            for d in DOMAINS:
                a=obj(*sampler.batch(12,test=d))
                dist.all_reduce(a);vals[d]=round(a.item()/2,6)
        score=sum(vals.values())/len(vals)
        if not math.isfinite(score):raise RuntimeError('non-finite holdout')
        if rank==0:
            if step and score<best:
                mark(model,OUT/'best.safetensors');best=score
            if final:mark(model,OUT/'final.safetensors')
        event('validation',step=step,active_seconds=elapsed,loss=vals,best=bool(step and score<=best),final=final)
        dist.barrier();model.train()
    report()
    # The 60-minute budget begins after loading, kernel warmup and base evaluation.
    seconds=int(os.environ.get('TRAIN_SECONDS','3600'))
    batch=int(os.environ.get('BATCH','16'))
    tick=time.monotonic();next_report=600;next_log=25
    while True:
        if step%25==0:sampler.refresh()
        opt.zero_grad(set_to_none=True)
        pct=min(1.,elapsed/seconds)
        lr=6e-5*min((step+1)/60.,1.)*(.25+.75*(1+math.cos(math.pi*pct))/2)
        for group in opt.param_groups:group['lr']=lr
        loss=ddp(*sampler.batch(batch))
        loss.backward()
        norm=nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True)
        opt.step();step+=1
        torch.cuda.synchronize()
        signal=torch.tensor([elapsed+time.monotonic()-tick],device='cuda',dtype=torch.float64)
        dist.broadcast(signal,src=0)
        active=signal.item()
        end=active>=seconds
        if active>=next_log or step==1 or end:
            tally=torch.tensor([sampler.tally[d] for d in DOMAINS]+[[len(sampler.used),0,0]],device='cuda')
            dist.all_reduce(tally)
            dist.all_reduce(loss.detach())
            event('step',step=step,active_seconds=round(active,3),loss=round(loss.item()/2,5),
                  unique=int(tally[-1,0]),counts=dict(zip(DOMAINS,tally[:-1].tolist())),shards=len(sampler.data),lr=lr)
            next_log=active+25
        if end or active>=next_report:
            elapsed=active
            report(final=end)
            if end:break
            next_report+=600;tick=time.monotonic()
    dist.destroy_process_group()
if __name__=='__main__':main()
