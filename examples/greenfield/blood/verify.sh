#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")"
reference=../../../reference-implementation
run_dir=$(mktemp -d)
trap 'rm -f -- "$run_dir/model.summary" "$run_dir/junit.xml"; rmdir -- "$run_dir"' EXIT
run() { uv run --locked --project "$reference" python "$@"; }

blood --version | grep -q '^blood 0[.]0[.]28 ' || { printf '%s\n' 'This pilot needs Blood 0.0.28' >&2; exit 1; }
blood check
run run_tests.py "$run_dir/junit.xml" | tee "$run_dir/model.summary"
diff -u model.summary "$run_dir/model.summary"
run defects.py

run "$reference/metamodel.py" spec.yaml --stage verification --root . --check-artifacts
run "$reference/metamodel.py" spec.yaml --root . --check-report "$run_dir/junit.xml" --test-map bindings.yaml --test-glob '*_tests.blood'
run "$reference/metamodel.py" spec.yaml --evidence-report
