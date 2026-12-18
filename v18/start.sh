#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export OMP_NUM_THREADS=2 RAYON_NUM_THREADS=3 TOKENIZERS_PARALLELISM=true
export HF_HUB_DISABLE_TELEMETRY=1 PYTHONUNBUFFERED=1
mkdir -p local-data/out
nvidia-smi --query-gpu=name,memory.total --format=csv
python3 fetch_model.py &
base=$!
python3 -m pip install --no-cache-dir --disable-pip-version-check -q 'transformers==5.4.0' 'pyarrow==19.0.1' 'numpy<2.3' 'safetensors>=0.5.3'
python3 -m pip install --no-cache-dir --disable-pip-version-check -q --no-deps 'fla-core==0.4.2' 'flash-linear-attention==0.4.2' 'einops==0.8.1'
wait "$base"
python3 data18.py > local-data/prep.log 2>&1 &
prep=$!
torchrun --standalone --nproc-per-node=2 train18.py
wait "$prep"
echo TEACHER_COMPLETE
