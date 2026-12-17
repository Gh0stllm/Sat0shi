"""SAT0SHI v12. Local regtest fixtures only, never use with real coins."""
import subprocess
from wire import HERE, H, U, Q, tag, field, tx, commit

SEQ = U(0xfffffffd)

def check(condition, label):
    if not condition:
        raise ValueError(label)

def push(x):
    check(1<=len(x)<=520,'push length')
    if len(x)<76:return bytes([len(x)])+x
    if len(x)<256:return b'\x4c'+bytes([len(x)])+x
    return b'\x4d'+len(x).to_bytes(2,'little')+x

def take(data,i):
    n=data[i]; i+=1
    if n==76:n=data[i];i+=1
    elif n==77:n=int.from_bytes(data[i:i+2],'little');i+=2
    else:check(1<=n<=75,'unexpected opcode')
    check(i+n<=len(data),'truncated data')
    return data[i:i+n], i+n

def lock(pub):return push(pub)+b'\xac'
def receiver(pub):
    return b'\x51\x20'+pub

class Author:
    def __init__(self):
        self.p=subprocess.Popen(['node',str(HERE/'signer.mjs')],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        self.pub=bytes.fromhex(self.p.stdout.readline().decode().strip())
        check(len(self.pub)==32,'missing regtest author')
    def sign(self,msg):
        self.p.stdin.write(msg.hex().encode()+b'\n')
        self.p.stdin.flush()
        out=bytes.fromhex(self.p.stdout.readline().decode().strip())
        check(len(out)==64,'signer failed')
        return out
    def close(self):
        self.p.stdin.close();self.p.wait(timeout=5);self.p.stdout.close()
        check(self.p.returncode==0,'signer exit')

def build(prev,index,v,leaf,outputs,signer):
    # BIP341 SIGHASH_DEFAULT for one script-path input and no annex.
    spk,control=commit(leaf)
    outpoint=prev+U(index)
    outs=b''.join(Q(n)+field(s) for n,s in outputs)
    digest=tag('TapSighash',b'\x00\x00'+U(2)+U(0)+H(outpoint)+H(Q(v))+H(field(spk))+
               H(SEQ)+H(outs)+b'\x02'+U(0)+tag('TapLeaf',b'\xc0'+field(leaf))+b'\x00'+U(0xffffffff))
    sig=signer.sign(digest)
    return tx(outpoint+b'\x00'+SEQ,outputs,[sig,leaf,control]),sig

def vb(item):return (item[3]+3)//4

def paid_change(prev,index,v,leaf,outputs,change,author):
    balance=v-sum(n for n,_ in outputs)
    example=tx(prev+U(index)+b'\x00'+SEQ,outputs+[(balance,change)],[bytes(64),leaf,bytes(33)])
    fee=vb(example); remaining=balance-fee
    check(remaining>=330,'insufficient fixture balance')
    item,_=build(prev,index,v,leaf,outputs+[(remaining,change)],author)
    check(vb(item)==fee,'fee estimation')
    return item,remaining

