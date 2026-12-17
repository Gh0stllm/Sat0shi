// Ephemeral, walletless validation for an isolated Bitcoin Core regtest worker.
// Only server code may call withCore. No external RPC URL or user-supplied flags.
import { spawn } from 'node:child_process';
import { chmod, copyFile, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { Agent, request } from 'node:http';
import { createServer } from 'node:net';
import { join, resolve } from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';

const host = '127.0.0.1';
const genesis = '0f9188f13cb7b2c71f2a335e3a4fc328bf5beb436012afca590b1a11466e2206';
const permitted = new Set([
  'getnetworkinfo', 'getpeerinfo', 'getblockchaininfo', 'getblockcount',
  'getindexinfo', 'getblockhash', 'getblockheader', 'getblock', 'getbestblockhash',
  'getrawtransaction', 'getmempoolentry', 'getmempoolinfo', 'getrawmempool',
  'gettxout', 'gettxoutsetinfo', 'getdescriptorinfo', 'decodescript',
  'decoderawtransaction', 'scantxoutset', 'testmempoolaccept', 'sendrawtransaction',
  'submitpackage', 'submitblock', 'generatetoaddress', 'generatetodescriptor',
  'generateblock', 'verifychain', 'setmocktime', 'validateaddress',
]);

async function loopbackPort() {
  return new Promise((accept, reject) => {
    const socket = createServer();
    socket.once('error', reject);
    socket.listen({host, port: 0, exclusive: true}, () => {
      const port = socket.address().port;
      socket.close(error => error ? reject(error) : accept(port));
    });
  });
}

function rpcClient(port, agent, cookie) {
  const authorization = 'Basic ' + Buffer.from(cookie.trim()).toString('base64');
  return async function rpc(method, ...params) {
    if (!permitted.has(method)) throw new Error('Unsupported regtest operation');
    const body = JSON.stringify({id: 1, method, params});
    const response = await new Promise((accept, reject) => {
      const req = request({
        host, port, agent, path: '/', method: 'POST', signal: AbortSignal.timeout(8000),
        headers: {authorization, 'content-type': 'application/json', 'content-length': Buffer.byteLength(body)},
      }, res => {
        const chunks = [];
        res.on('error', () => reject(new Error('Core response interrupted')));
        res.on('data', b => chunks.push(b));
        res.on('end', () => {
          try { accept(JSON.parse(Buffer.concat(chunks).toString('utf8'))); }
          catch { reject(new Error('Invalid Core response ' + res.statusCode)); }
        });
      });
      req.on('error', () => reject(new Error('Core RPC unavailable')));
      req.end(body);
    });
    if (response.error) {
      // Never include the wire request, cookie or raw Core log in exceptions.
      const code = Number(response.error.code);
      throw Object.assign(new Error('Core ' + method + ' failed (' + code + ')'), {code});
    }
    if (response.id !== 1 || !('result' in response)) throw new Error('Unexpected Core response');
    return response.result;
  };
}

export async function withCore(callback) {
  const dir = await mkdtemp('/tmp/sat0shi-core-');
  const agent = new Agent({keepAlive: true, maxSockets: 2});
  let child, closed, ended = false, failure = '';
  try {
    let executable;
    if (process.env.SATOSHI_BIN) {
      executable = resolve(process.env.SATOSHI_BIN, 'bitcoind');
    } else {
      // Function bundles may strip executable permissions. Only /tmp is writable.
      executable = join(dir, 'bitcoind');
      await copyFile(join(process.cwd(), 'assets', 'bitcoind'), executable);
      await chmod(executable, 0o700);
    }
    const port = await loopbackPort();
    const config = join(dir, 'bitcoin.conf');
    await writeFile(config, '', {mode: 0o600, flag: 'wx'});
    child = spawn(executable, [
      '-datadir=' + dir, '-conf=' + config, '-nosettings', '-regtest', '-server=1',
      '-assumevalid=0', '-disablewallet', '-listen=0', '-networkactive=0',
      '-dnsseed=0', '-fixedseeds=0', '-discover=0', '-connect=0', '-dns=0',
      '-rpcbind=' + host, '-rpcallowip=' + host, '-rpcport=' + port,
      '-acceptnonstdtxn=0', '-txindex=1', '-persistmempool=0', '-printtoconsole=0',
      '-par=1', '-dbcache=32', '-maxmempool=12', '-rpcthreads=2',
    ], {cwd: dir, env: {HOME: dir, TMPDIR: dir, LC_ALL: 'C'}, stdio: 'ignore'});
    closed = new Promise(done => {
      child.once('error', err => { failure = err.code || 'spawn'; });
      child.once('close', (code, signal) => {
        ended = true;
        failure ||= signal || String(code);
        done();
      });
    });
    const deadline = Date.now() + 8000;
    let rpc;
    for (;;) {
      if (ended) throw new Error('Isolated Core startup failed (' + failure + ')');
      if (Date.now() >= deadline) throw new Error('Isolated Core startup timeout');
      try {
        if (!rpc) rpc = rpcClient(port, agent, await readFile(join(dir, 'regtest', '.cookie'), 'utf8'));
        if ((await rpc('getindexinfo', 'txindex')).txindex?.synced) break;
      } catch (e) {
        if (typeof e.code === 'number' && e.code !== -28) throw e;
      }
      await sleep(35);
    }
    if ((await rpc('getblockchaininfo')).chain !== 'regtest' ||
        (await rpc('getblockhash', 0)) !== genesis ||
        (await rpc('getnetworkinfo')).networkactive !== false ||
        (await rpc('getpeerinfo')).length !== 0) {
      throw new Error('Refusing any connected or non-regtest network');
    }
    return await callback(rpc);
  } finally {
    agent.destroy();
    if (child && !ended) {
      child.kill('SIGTERM');
      const timer = setTimeout(() => { if (!ended) child.kill('SIGKILL'); }, 2000);
      try { await closed; } finally { clearTimeout(timer); }
    }
    await rm(dir, {recursive: true, force: true});
  }
}

export async function testCanary() {
  return withCore(async rpc => {
    const {subversion: version} = await rpc('getnetworkinfo');
    const {address} = await rpc('decodescript', '0014' + '00'.repeat(20));
    const [block] = await rpc('generatetoaddress', 1, address);
    const height = await rpc('getblockcount');
    if (height !== 1 || block !== await rpc('getbestblockhash')) throw new Error('Canary failed');
    return {version, height};
  });
}
