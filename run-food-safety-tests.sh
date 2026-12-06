#!/bin/bash
# Live tests B-E against the public webhook, 75s apart (Groq free tier 8K TPM).
# Test A already ran live (HTTP 200, 4 SAFE / 1 ACTION / 1 DISCARD, AI brief correct).
# Run from the staged dir.
cd ~/workspace/linkedin/staged/2026-12-05-food-safety-temp || exit 1
BASE=https://chuck-jumbo-compress.ngrok-free.dev/webhook/foodsafety
for t in b c d e; do
  echo "=== test $t $(date +%H:%M:%S) ==="
  curl -s -w "\nHTTP %{http_code} in %{time_total}s\n" --max-time 180 -X POST "$BASE" \
    -H 'Content-Type: application/json' -d "@tests/test-$t.json" -o "tests/test-$t.response.json"
  sleep 75
done
echo "ALL DONE $(date +%H:%M:%S)"
