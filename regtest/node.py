"""Use a fresh, walletless regtest daemon. Optional local-only regtest P2P."""
from wire import *
from contextlib import contextmanager
import socket,http.client,base64,shutil
@contextmanager
def node(funding, listen_port=None):
    bindir=os.getenv('SATOSHI_BIN')
    exe=str(Path(bindir)/'bitcoind') if bindir else shutil.which('bitcoind')
    if not exe:raise RuntimeError('Set SATOSHI_BIN to the Bitcoin Core bin folder')
    with tempfile.TemporaryDirectory() as tmp:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        genesis=bytes.fromhex('0f9188f13cb7b2c71f2a335e3a4fc328bf5beb436012afca590b1a11466e2206')[::-1]
        outputs=funding if isinstance(funding,list) else [funding]
        records=[];tip=genesis
        for h in range(1,101):
            tip,b,c=block(tip,h,outputs)
            if h==1:prev=c
            records.append(b)
        path=Path(tmp)/'setup.dat';path.write_bytes(b''.join(records))
        args=[exe,'-datadir='+tmp,'-regtest','-assumevalid=0','-listen=0','-networkactive=0','-disablewallet','-dnsseed=0','-connect=0','-discover=0','-rpcbind=127.0.0.1','-rpcport='+str(port),'-acceptnonstdtxn=0','-server=1','-printtoconsole=0','-persistmempool=0']
        if listen_port is not None:
            if type(listen_port)!=int or not 1024<=listen_port<=65535:
                raise ValueError('Invalid local port')
            args.remove('-listen=0')
            args.extend(['-listen=1','-bind=127.0.0.1:'+str(listen_port),
                         '-onlynet=ipv4','-fixedseeds=0','-dns=0','-listenonion=0',
                         '-natpmp=0'])
        subprocess.run(args+['-stopafterblockimport'],check=True,capture_output=True,timeout=20)
        proc=subprocess.Popen(args+['-loadblock='+str(path)],stdout=subprocess.DEVNULL)
        def rpc(method,*params):
            auth=base64.b64encode((Path(tmp)/'regtest/.cookie').read_bytes().strip()).decode()
            con=http.client.HTTPConnection('127.0.0.1',port,timeout=40)
            try:
                con.request('POST','/',json.dumps(dict(id=1,method=method,params=params)),{'Authorization':'Basic '+auth,'Content-Type':'application/json'})
                obj=json.loads(con.getresponse().read())
                if obj.get('error'):raise RuntimeError(obj['error'])
                return obj['result']
            finally:con.close()
        try:
            for _ in range(300):
                if proc.poll()!=None:raise RuntimeError('Regtest startup failed')
                try:
                    if rpc('getblockcount')==100:break
                except (OSError,RuntimeError):pass
                time.sleep(.05)
            else:raise RuntimeError('Setup import failed')
            if rpc('getblockchaininfo')['chain']!='regtest' or rpc('getnetworkinfo')['networkactive']:
                raise RuntimeError('Refusing a connected node or a public network')
            addr=rpc('decodescript','0014'+'00'*20)['address']
            yield rpc,prev,addr
        finally:
            if proc.poll() is None:proc.terminate()
            proc.wait(timeout=20)
