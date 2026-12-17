"""Self-contained inscription body, deterministic escaped question and local reader."""
from functools import lru_cache
import html
import subprocess
from wire import HERE,H
from wire_auth import check,push,take
MIME=b'text/html;charset=utf-8'
ORD=b'\x00\x63'+push(b'ord')+push(b'\x01')+push(MIME)+push(b'\x09')+push(b'br')+push(b'\x05')
# The only lookup is the ordinal's own raw transaction, including its witness.
V1=HERE/'covers'/'v1'
RECURSE=(V1/'recursive.js').read_text()
def body(q):
    # Substitute the escaped user data last. Never use it inside JS, attributes or CSS.
    template=(V1/'template.html').read_text()
    js=(V1/'replay.js').read_text()+RECURSE
    check('</script' not in js.lower() and template.count('{{QUESTION}}')==1,'template')
    text=template.replace('{{READER}}',js).replace('{{SEED}}',H(q).hex()[:8].upper())
    return text.replace('{{QUESTION}}',html.escape(q.decode('ascii'))).encode()

def codec(payload,decode=False):
    # Brotli is built into the existing Node dependency.
    transform='z.brotliDecompressSync(b,{maxOutputLength:32000})' if decode else 'z.brotliCompressSync(b,{params:{[z.constants.BROTLI_PARAM_QUALITY]:9}})'
    return subprocess.run(['node','-e',"const z=require('node:zlib'),b=require('node:fs').readFileSync(0);process.stdout.write("+transform+")"],
                          input=payload,stdout=subprocess.PIPE,check=True,timeout=5).stdout

@lru_cache(maxsize=128)
def pack(q):
    packed=codec(body(q))
    return packed

def prefix(q,data):
    n=len(q)
    # Metadata tag 5 carries a CBOR text copy so even readers without
    # Brotli can match the inscription to the actual Tapscript prompt.
    meta=(bytes([96+n]) if n<24 else bytes([120,n]))+q
    parts=b''.join(push(data[i:i+520]) for i in range(0,len(data),520))
    return ORD+push(meta)+b'\x00'+parts+b'\x68'

def unpack(leaf):
    check(leaf.startswith(ORD),'SAT0SHI HTML header')
    meta,pos=take(leaf,len(ORD))
    q=meta[2:] if meta[0]==120 else meta[1:]
    check(leaf[pos]==0,'body start')
    pos+=1
    data=bytearray()
    while leaf[pos]!=104:
        block,pos=take(leaf,pos)
        data.extend(block)
        check(len(data)<24000,'body length')
    data=bytes(data)
    check(leaf[:pos+1]==prefix(q,data),'canonical inscription')
    # Compressed streams can differ across Brotli releases. Only approved
    # HTML bytes may be served or displayed by this local application.
    check(data==pack(q) or codec(data,True)==body(q),'unexpected HTML')
    return q,pos+1,data
