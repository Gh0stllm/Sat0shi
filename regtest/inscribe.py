"""Bitcoin Core regtest inscription queue for SAT0SHI. No real coins or wallet.

A local fixture pays to an intentionally public OP_TRUE taproot leaf. Each
question gets its own signed reveal and a real text Ordinals envelope. Never
use this funding scheme or these addresses with real money.
"""
import base64
from contextlib import closing, contextmanager
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time

import cover
from ask import FUND, GUARD, leaf_for
from wire import HERE, H, U, commit, tx
from wire_auth import Author, SEQ, check, paid_change, push, receiver, take, vb


ORD = b'\x00\x63' + push(b'ord') + push(b'\x01') + push(b'text/plain;charset=utf-8') + b'\x00'
SEED = b'\x51'
FAUCET, CONTROL = commit(SEED)


def envelope(q,legacy=False):
    check(isinstance(q, bytes) and 1 <= len(q) <= 96 and all(32 <= b <= 126 for b in q),
          'Use 1 to 96 printable ASCII characters')
    words = re.findall(rb'[a-zA-Z0-9]+', q)
    check(1 <= len(words) <= 14 and max(map(len, words)) <= 15,
          'Use 1 to 14 words of up to 15 characters')
    if legacy:return ORD + push(q) + b'\x68'
    return cover.prefix(q,cover.pack(q))


def extract(leaf, code):
    """Return pubkey, inscription body and exact replay script after authentication."""
    if leaf.startswith(ORD):
        q, _ = take(leaf, len(ORD))
        prefix=envelope(q,legacy=True)
    else:
        q,size,_=cover.unpack(leaf)
        prefix=leaf[:size]
    pub, _ = take(leaf,len(prefix))
    check(len(pub)==32, 'author')
    check(leaf == prefix + leaf_for(pub, q, code), 'question or generator mismatch')
    return pub, q, leaf[len(prefix) + len(push(pub)) + len(GUARD):]


def _parent(outpoint, value, dest):
    # Use one mature fixture for each pending submission. Change is recycled
    # only after confirmation, so unrelated submissions have no dependencies.
    def make(change):
        return tx(outpoint + b'\x00' + SEQ, [(FUND, dest), (change, FAUCET)], [SEED, CONTROL])
    fee = vb(make(0))
    change = value - FUND - fee
    check(change >= 330, 'insufficient local fixture')
    return make(change)


def quote(q, code, *, stored=None):
    """Measure complete wire sizes without generating keys or running inference."""
    pub = bytes(32)
    leaf = stored if stored is not None else envelope(q) + leaf_for(pub, q, code)
    parent = _parent(bytes(36), FUND * 2, receiver(pub))
    reveal = tx(bytes(36) + b'\x00' + SEQ, [(FUND, receiver(pub))], [bytes(64), leaf, bytes(33)])
    check(reveal[3] <= 400000, 'execution exceeds standard transaction weight')
    units = vb(parent) + vb(reveal)
    return dict(bytes=len(parent[0])+len(reveal[0]), vbytes=units, fee=units)


def _sats(output):
    return round(output['value'] * 100_000_000)


class Engine:
    def __init__(self, rpc, code):
        self._rpc = rpc
        self._code = code
        self._lock = threading.RLock()
        self._address = rpc('decodescript', FAUCET.hex())['address']
        if self.height() < 199:
            # 100 spendable coinbases on first open. No mining during submit.
            rpc('generatetoaddress', 199-self.height(), self._address)
        self._pool = []

    def height(self):
        return self._rpc('getblockcount')

    def _take(self):
        # Use a confirmed, still unspent fixture. Survives restarts and does
        # not require storing an author key between transactions.
        for attempt in range(2):
            if not self._pool:
                scan = self._rpc('scantxoutset', 'start', ['raw('+FAUCET.hex()+')'])
                check(scan['success'], 'fixture scan interrupted')
                self._pool = [(o['txid'], o['vout']) for o in scan['unspents']
                              if round(o['amount'] * 100_000_000) >= FUND+1000]
            while self._pool:
                txid, index = self._pool.pop()
                coin = self._rpc('gettxout', txid, index, True)
                if coin and (not coin['coinbase'] or coin['confirmations'] >= 100):
                    return bytes.fromhex(txid)[::-1] + U(index), _sats(coin)
        raise RuntimeError('No mature local fixture available. Wait for a block.')

    def submit(self, q, code):
        check(code == self._code, 'unexpected generator')
        cost = quote(q, code)
        with self._lock, closing(Author()) as signer:
            leaf = envelope(q) + leaf_for(signer.pub, q, code)
            outpoint, value = self._take()
            parent = _parent(outpoint, value, commit(leaf)[0])
            reveal, after = paid_change(parent[1], 0, FUND, leaf, [], receiver(signer.pub), signer)
            check(cost['fee'] == vb(parent) + FUND - after, 'fee changed')
            check(cost['bytes'] == len(parent[0]) + len(reveal[0]), 'size changed')
            raws = [entry[0].hex() for entry in (parent, reveal)]
            checks = self._rpc('testmempoolaccept', raws)
            if len(checks) != 2 or not all(row.get('allowed') for row in checks):
                raise ValueError('Bitcoin Core rejected the regtest transaction pair')
            for raw, entry in zip(raws, (parent, reveal)):
                check(self._rpc('sendrawtransaction', raw) == entry[1][::-1].hex(), 'transaction ID')
            # Save pending history even if the app exits before a block.
            self._rpc('savemempool')
            txid = reveal[1][::-1].hex()
            return dict(id=txid, commit=parent[1][::-1].hex(), cover=True, inscription=txid+'i0', **cost)

    def mine(self):
        with self._lock:
            return self._rpc('generatetoaddress', 1, self._address)[0]

    def get(self, txid):
        """Only read canonical SAT0SHI pairs from the local Core node."""
        check(bool(re.fullmatch(r'[0-9a-f]{64}', txid)), 'transaction ID')
        with self._lock:
            reveal = self._rpc('getrawtransaction', txid, True)
            check(len(reveal['vin']) == len(reveal['vout']) == 1, 'reveal topology')
            vin = reveal['vin'][0]
            check(vin.get('vout') == 0 and len(vin.get('txinwitness', [])) == 3, 'reveal input')
            sig, leaf, control = map(bytes.fromhex, vin['txinwitness'])
            pub, q, post = extract(leaf, self._code)
            parent = self._rpc('getrawtransaction', vin['txid'], True)
            check(len(parent['vin']) == 1 and len(parent['vout']) == 2, 'commit topology')
            pay, change = parent['vout']
            check(len(sig) == 64 and commit(leaf) == (bytes.fromhex(pay['scriptPubKey']['hex']), control),
                  'taproot commitment')
            check(reveal['vout'][0]['scriptPubKey']['hex'] == receiver(pub).hex(), 'inscription output')
            prev = parent['vin'][0]
            check(prev.get('txinwitness') == [SEED.hex(), CONTROL.hex()], 'fixture witness')
            source = self._rpc('getrawtransaction', prev['txid'], True)['vout'][prev['vout']]
            check(source['scriptPubKey']['hex'] == change['scriptPubKey']['hex'] == FAUCET.hex(),
                  'fixture source')
            check(_sats(pay) == FUND and _sats(source)-FUND-_sats(change) == parent['vsize']
                  and FUND-_sats(reveal['vout'][0]) == reveal['vsize'], 'actual fees')
            cost = quote(q, self._code,stored=leaf)
            check(parent['size']+reveal['size'] == cost['bytes'] and
                  parent['vsize']+reveal['vsize'] == cost['vbytes'], 'actual wire size')
            block = reveal.get('blockhash')
            if block:
                header = self._rpc('getblockheader', block)
                check(header['confirmations'] > 0, 'no longer confirmed')
                height, created = header['height'], header['time']
            else:
                height, created = None, self._rpc('getmempoolentry', txid)['time']
            return dict(id=txid, commit=parent['txid'], raw=reveal['hex'], parent_raw=parent['hex'],
                        block=block, height=height, created=created, question=q.decode('ascii'),
                        post=post, cover=leaf.startswith(cover.ORD), inscription=txid+'i0', **cost)

    def recover(self):
        """Rebuild history directly from the isolated chain and pending queue."""
        with self._lock:
            ids = []
            for h in range(101, self.height()+1):
                block = self._rpc('getblock', self._rpc('getblockhash', h), 1)
                ids.extend(block['tx'][1:])
            ids.extend(self._rpc('getrawmempool'))
        for txid in ids:
            try:
                yield self.get(txid)
            except ValueError:
                # Fixture spends and other non-reveal transactions.
                continue


@contextmanager
def chain(datadir, code=None):
    """Own a dedicated Core process, wallet disabled, local RPC only, no peers.

    The optional code argument is for isolated unit tests with a tiny script.
    Normal startup requires the pinned generator.
    """
    if code is None:
        from ask import PIN
        code = (HERE / 'generator.tapscript').read_bytes()
        check(H(code).hex() == PIN, 'unexpected generator')
    folder = os.getenv('SATOSHI_BIN')
    exe = str(Path(folder)/'bitcoind') if folder else shutil.which('bitcoind')
    if not exe:
        raise RuntimeError('Set SATOSHI_BIN to the Bitcoin Core bin folder')
    root = Path(datadir).resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    with tempfile.NamedTemporaryFile(dir=root) as empty:
        args = [exe, '-datadir='+str(root), '-conf='+empty.name, '-nosettings', '-regtest',
                '-assumevalid=0', '-listen=0', '-networkactive=0', '-disablewallet',
                '-dnsseed=0', '-connect=0', '-discover=0', '-rpcbind=127.0.0.1',
                '-rpcport='+str(port), '-acceptnonstdtxn=0', '-server=1', '-printtoconsole=0',
                '-persistmempool=1', '-txindex=1']
        proc = subprocess.Popen(args, stdout=subprocess.DEVNULL)
        def rpc(method, *params):
            cookie = (root/'regtest/.cookie').read_bytes().strip()
            headers = {'Authorization': 'Basic '+base64.b64encode(cookie).decode(),
                       'Content-Type': 'application/json'}
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=40)
            try:
                conn.request('POST', '/', json.dumps(dict(id=1, method=method, params=params)), headers)
                row = json.loads(conn.getresponse().read())
                if row.get('error'):
                    raise RuntimeError(row['error'])
                return row['result']
            finally:
                conn.close()
        try:
            for _ in range(600):
                if proc.poll() is not None:
                    raise RuntimeError('Regtest startup failed')
                try:
                    if (rpc('getindexinfo', 'txindex').get('txindex', {}).get('synced')
                            and rpc('getmempoolinfo')['loaded']):
                        break
                except (OSError, RuntimeError):
                    pass
                time.sleep(.05)
            else:
                raise RuntimeError('Regtest startup timed out')
            check(rpc('getblockchaininfo')['chain'] == 'regtest' and
                  not rpc('getnetworkinfo')['networkactive'] and not rpc('getpeerinfo'),
                  'refusing a connected node or public network')
            engine = Engine(rpc, code)
            engine._port = port
            yield engine
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=30)


def _ord_check(executable, engine, root, rows, browser=None):
    """Independently index the mined transactions in a temporary ord explorer."""
    folder = root / 'ord-check'
    folder.mkdir()
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    args = [executable, '--regtest', '--bitcoin-rpc-url', '127.0.0.1:'+str(engine._port),
            '--cookie-file', str(root/'regtest/.cookie'), '--config-dir', str(folder),
            '--data-dir', str(folder), '--index-cache-size', '16777216', 'server',
            '--http', '--address', '127.0.0.1', '--http-port', str(port)]
    # Never inherit an operator's ORD_* settings or a proxy for localhost.
    env = {'PATH': os.environ.get('PATH', ''), 'HOME': str(folder)}
    version = subprocess.check_output([executable, '--version'], env=env, text=True).strip()
    proc = subprocess.Popen(args, env=env, stdout=subprocess.DEVNULL)
    def fetch(path):
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        try:
            conn.request('GET', path, headers={'Accept': 'application/json','Accept-Encoding':'br' if path.startswith('/content/') else 'identity'})
            response = conn.getresponse()
            return response.status, response.getheader('content-type'), response.read()
        finally:
            conn.close()
    try:
        for _ in range(300):
            check(proc.poll() is None, 'ord startup failed')
            try:
                status, _, height = fetch('/blockheight')
                if status == 200 and int(height) == engine.height():
                    break
            except OSError:
                pass
            time.sleep(.1)
        else:
            raise TimeoutError('ord indexing')
        for row in rows:
            item = row['inscription']
            status, mime, body = fetch('/content/'+item)
            check(status == 200 and mime == cover.MIME.decode(), 'ord content type')
            check(cover.codec(body,True) == cover.body(row['question'].encode('ascii')), 'ord HTML body')
            status,_,tx = fetch('/r/tx/'+row['id'])
            check(status==200 and json.loads(tx)==row['raw'],'recursive raw transaction')
            status, _, meta = fetch('/inscription/'+item)
            data = json.loads(meta)
            check(status == 200 and data['id'] == item and data['height'] == row['height']
                  and data['satpoint'] == row['id']+':0:0', 'ord inscription location')
        if browser:browser(port,rows)
        return dict(version=version,checked=len(rows),body_mime_id_height_satpoint=True,recursive_tx=True,html=True)
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=20)


def self_test(ord_exe=None,browser=None):
    """Exercise real pending, restart, mining, cold recovery and reader checks."""
    from generate import render, decode_trace, lexicon, trace
    code = (HERE / 'generator.tapscript').read_bytes()
    questions = [b'What is a UTXO?', b'Why do miners earn rewards?',
                 b'How do Bitcoin nodes verify transactions and secure the blockchain from double spending attacks?']
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        with chain(root) as engine:
            submissions = [engine.submit(q, code) for q in questions]
            for row, q in zip(submissions, questions):
                check(row['fee'] == quote(q, code)['fee'], 'quoted price')
                check(engine.get(row['id'])['height'] is None, 'pending')
        with chain(root) as engine:
            check(set(row['id'] for row in engine.recover() if row['height'] is None)
                  == set(row['id'] for row in submissions), 'mempool recovery')
            block = engine.mine()
        with chain(root) as engine:
            rows = list(engine.recover())
            check({x['id'] for x in rows} == {x['id'] for x in submissions}, 'history recovery')
            check(engine._rpc('verifychain', 4, 0), 'Core verification')
            report = dict(regtest=True, pinned=H(code).hex(), pending_recovered=len(rows),
                          block=block, height=engine.height(), questions=[])
            labels = lexicon(code)
            for row in rows:
                check(row['block'] == block, 'confirmed status')
                seq = decode_trace(trace(row['post'])[0], labels)
                row['answer']=render(labels,seq)
                vin = engine._rpc('getrawtransaction', row['id'], True)['vin'][0]
                leaf = bytes.fromhex(vin['txinwitness'][1])
                q = row['question'].encode('ascii')
                # Alter only the inscription, leaving the actual Script input alone.
                try:
                    extract(leaf.replace(q, b'X'*len(q), 1), code)
                except ValueError:
                    pass
                else:
                    raise AssertionError('tampered question accepted')
                report['questions'].append(dict(question=row['question'], answer=render(labels, seq),
                                                inscription=row['inscription'], bytes=row['bytes'],
                                                vbytes=row['vbytes'], fee=row['fee'],html_bytes=len(cover.body(q)),brotli_bytes=len(cover.pack(q)),extra_bytes=row['bytes']-quote(q,code,stored=ORD+push(q)+b'\x68'+leaf_for(bytes(32),q,code))['bytes']))
            report['ord'] = _ord_check(ord_exe, engine, root, rows,browser) if ord_exe else None
            return report


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Isolated local inscription test')
    parser.add_argument('--self-test', action='store_true', required=True)
    parser.add_argument('--ord', help='Optional path to an installed ord executable')
    print(json.dumps(self_test(parser.parse_args().ord), indent=2))
