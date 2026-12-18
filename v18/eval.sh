#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export TRITON_PTXAS_PATH="$PWD/nvtools/nvidia/cuda_nvcc/bin/ptxas" OMP_NUM_THREADS=2
tag=${1:-best}
python3 -u teacher_eval.py 0 "$tag" &
a=$!
python3 -u teacher_eval.py 1 "$tag" &
b=$!
wait "$a"
wait "$b"
