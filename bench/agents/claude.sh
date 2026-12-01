#!/bin/sh
# Claude Code headless adapter: bench.py runs it in the workspace with the task file as $1.
# BENCH_MODEL selects the model (default: the CLI default); usage goes to $BENCH_OUT/usage.json.
set -eu
out=$(mktemp)
claude -p "Do the task described in TASK.md. Work only in this directory." \
  --output-format json --permission-mode acceptEdits \
  --allowedTools "Bash Read Edit Write Glob Grep" \
  ${BENCH_MODEL:+--model "$BENCH_MODEL"} < /dev/null > "$out"
cp "$out" "$BENCH_OUT/agent.json"
python3 -c 'import json,sys; u=json.load(open(sys.argv[1]))["usage"]; json.dump({"input_tokens": u["input_tokens"]+u.get("cache_read_input_tokens",0)+u.get("cache_creation_input_tokens",0), "output_tokens": u["output_tokens"]}, open(sys.argv[2],"w"))' "$out" "$BENCH_OUT/usage.json"
