#!/usr/bin/env bash
# Only run inference after the complete hour and the final checkpoint.
set -eu
cd "$(dirname "$0")"
for i in {1..820};do
  if test -s local-data/out/final.safetensors && grep -q '"final": true' local-data/out/training.jsonl; then
    sleep 5
    if bash student.sh best > student.log 2>&1; then echo student_done; else echo student_failed; fi
    bash eval.sh best > eval.log 2>&1
    echo evaluation_done
    exit
  fi
  sleep 5
done
echo wait_timeout
exit 1
