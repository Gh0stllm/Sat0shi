"""Stage just the verified public mainnet UI and its read-only server modules."""
from pathlib import Path
import shutil,hashlib,tempfile
root=Path(__file__).resolve().parent
deps=['netlify.toml','package-lock.json','package.json','functions/sat.mjs','funding.mjs','verify.mjs','reader.mjs','leaf.mjs','assets/cover.html','assets/program.bin']
public=['app.js','replay.js','wallet.js','wallet.css','style.css','mark.svg','horizon.svg','index.html','_headers']
assert hashlib.sha256((root/'assets/program.bin').read_bytes()).hexdigest()=='397f07ba66dd6b80f0d6e9b7e4287185151cd6e75fd3a01907c9d34925a6de57'
assert hashlib.sha256((root/'assets/cover.html').read_bytes()).hexdigest()=='2831a27845884e321a9355bc438b5617d1140429063536234aab3e1054ef9c98'
target=Path(tempfile.mkdtemp(prefix='sat0shi-mainnet-'))
for f in deps+['site/'+file for file in public]:
    src=root/f
    if not src.is_file() or src.is_symlink():raise ValueError(f)
    if f.endswith(('.mjs','.js','.html')) and any(needle in src.read_bytes().lower() for needle in [b'regtest', b'simulated btc', b'-----begin private key', b'sk-orbio-', b'bitcoin-cli', b'bitcoind', b'local-data']):raise ValueError(f)
    (target/f).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src,target/f)
shutil.copytree(root/'node_modules',target/'node_modules',symlinks=True)
print(target)
