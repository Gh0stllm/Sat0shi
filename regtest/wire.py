"""Walletless, network-disabled Bitcoin Core regtest block-import test. No live chain.
Only public point operations are used to create a single-leaf taproot commitment.
The synthetic fixtures are for isolated experiments only. Never fund these scripts.
"""
import os, re, subprocess, sys, hashlib, tempfile, json, struct, time
from pathlib import Path
HERE=Path(__file__).resolve().parent
ZERO=bytes(32)
U=lambda n:struct.pack('<I',n)
Q=lambda n:struct.pack('<Q',n)
H=lambda b:hashlib.sha256(b).digest()
D=lambda b:H(H(b))
def tag(s,b):return H(H(s.encode())*2+b)
def var(n):
    if n<253:return bytes([n])
    if n<65536:return b'\xfd'+struct.pack('<H',n)
    return b'\xfe'+U(n)
def field(x):return var(len(x))+x
def vector(items):return var(len(items))+b''.join(field(s) for s in items)
def pointadd(a,b):
    if a is None:return b
    if b is None:return a
    x,y=a; u,v=b
    if u==x and (y+v)%P==0:return None
    slope=(3*x*x*pow(2*y,-1,P) if a==b else (v-y)*pow(u-x,-1,P))%P
    z=(slope*slope-x-u)%P
    return z,(slope*(x-z)-y)%P
P=2**256-2**32-977
G=(0x79be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798,
   0x483ada7726a3c4655da4fbfc0e1108a8fd17b448a68554199c47d08ffb10d4b8)
def commit(code):
    return commit_root(tag('TapLeaf',b'\xc0'+field(code)))
def commit_root(root):
    if len(root)!=32:raise ValueError('Taproot Merkle root')
    # BIP341 suggested internal NUMS point. No secret key.
    xbytes=bytes.fromhex('50929b74c1a04954b78b4b6035e97a5e078a5a0f28ec96d547bfee9ace803ac0')
    x=int.from_bytes(xbytes,'big')
    y=pow((x**3+7)%P,(P+1)//4,P)
    assert y*y%P==(x**3+7)%P
    out=(x,P-y if y&1 else y)
    tweak=int.from_bytes(tag('TapTweak',xbytes+root),'big')
    assert tweak<0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
    base=G
    while tweak:
        if tweak&1:out=pointadd(out,base)
        base=pointadd(base,base)
        tweak>>=1
    return b'\x51\x20'+out[0].to_bytes(32,'big'),bytes([0xc0+(out[1]&1)])+xbytes
def tx(inp,outs,wit=None):
    body=b'\x01'+inp+var(len(outs))+b''.join(Q(v)+field(s) for v,s in outs)
    stripped=U(2)+body+U(0)
    raw=U(2)+b'\x00\x01'+body+vector(wit)+U(0) if wit is not None else stripped
    return raw,D(stripped),D(raw),3*len(stripped)+len(raw)
def coinbase(h,dest,wtx=None):
    assert 1<=h<32768
    height=bytes([80+h]) if h<=16 else (bytes([1,h]) if h<128 else b'\x02'+struct.pack('<H',h))
    inp=ZERO+b'\xff'*4+field(height+b'\x00')+b'\xff'*4
    # One artificial coinbase funds all independent tests, never more than the subsidy.
    outs=list(dest) if h==1 else [(0,b'\x6a')]
    if wtx is not None:
        outs.append((0,bytes.fromhex('6a24aa21a9ed')+D(D(ZERO+wtx)+ZERO)))
    return tx(inp,outs,[ZERO] if wtx is not None else None)
def block(parent,h,miner,spend=None):
    cb=coinbase(h,miner,None if spend is None else spend[2])
    root=cb[1] if spend is None else D(cb[1]+spend[1])
    head=U(0x20000000)+parent+root+U(1700000000+600*h)+U(0x207fffff)
    for i in range(10000):
        digest=D(head+U(i))
        if int.from_bytes(digest,'little')<=0x7fffff<<232:break
    else:raise RuntimeError('Regtest block build failed')
    payload=head+U(i)+(b'\x01'+cb[0] if spend is None else b'\x02'+cb[0]+spend[0])
    return digest,b'\xfa\xbf\xb5\xda'+U(len(payload))+payload,cb[1]
