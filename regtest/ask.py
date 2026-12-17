"""Prebuild a signed commitment and a single question-only execution spend.
There is no response publisher or candidate search. Local Bitcoin Core regtest only.
"""
from contextlib import closing
from pathlib import Path
import json, socket, sys, time
from node import node
from wire import tx, U, block, H, HERE, commit
from wire_auth import check, push, lock, receiver, paid_change, Author, vb

PIN='397f07ba66dd6b80f0d6e9b7e4287185151cd6e75fd3a01907c9d34925a6de57'
FUND=1_000_000
GUARD=b'\xad\x74\x00\x9d'  # CHECKSIGVERIFY DEPTH 0 NUMEQUALVERIFY

def leaf_for(pub,q,code):
    # Serialize the original bytes literally. Do not parse, normalize,
    # select weights, or compute the response on the sender.
    # Two scratch cells are created in the program, never supplied by a spender.
    return push(pub)+GUARD+b'\x00\x00'+b''.join(push(bytes([c])) for c in q)+code

def make(q,code):
    with closing(Author()) as signer:
        pub=signer.pub
        seed=lock(pub)
        funding=(FUND,commit(seed)[0])
        first=block(bytes.fromhex('0f9188f13cb7b2c71f2a335e3a4fc328bf5beb436012afca590b1a11466e2206')[::-1],1,[funding])[2]
        leaf=leaf_for(pub,q,code)
        parent,balance=paid_change(first,0,FUND,seed,[],commit(leaf)[0],signer)
        spend,rem=paid_change(parent[1],0,balance,leaf,[],receiver(pub),signer)
        check(rem+vb(parent)+vb(spend)==FUND,'fee accounting')
        check(spend[3]<=400000,'too large')
    return pub,funding,parent,spend

def ports():
    with socket.socket() as a, socket.socket() as b:
        for s in (a,b):s.bind(('127.0.0.1',0))
        return a.getsockname()[1],b.getsockname()[1]

def wait(condition,label):
    until=time.monotonic()+180
    while time.monotonic()<until:
        if condition():return
        time.sleep(.1)
    raise TimeoutError(label)

def only_local(*nodes):
    for rpc in nodes:
        peers=rpc('getpeerinfo')
        check(rpc('getblockchaininfo')['chain']=='regtest' and len(peers)==1 and
              peers[0]['addr'].startswith('127.0.0.1:'),'unexpected peer')

