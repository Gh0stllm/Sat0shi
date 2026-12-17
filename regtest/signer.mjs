// Disposable regtest authorizer. No wallet, persistent key, RPC or network.
import {createInterface} from 'node:readline';
const {schnorr}=await import('@noble/curves/secp256k1.js');
const {secretKey,publicKey}=schnorr.keygen();
console.log(Buffer.from(publicKey).toString('hex'));
for await (const line of createInterface({input:process.stdin})) {
  if(!/^[0-9a-f]{64}$/.test(line)) throw Error('bad test digest');
  const digest=Buffer.from(line,'hex');
  const signature=schnorr.sign(digest,secretKey);
  if(!schnorr.verify(signature,digest,publicKey)) throw Error('test signature invalid');
  console.log(Buffer.from(signature).toString('hex'));
}
secretKey.fill(0);
