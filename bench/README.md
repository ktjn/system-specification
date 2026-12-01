# Agent benchmark (M0)

Measures whether the specification and toolkit docs help an agent change code correctly ([plan § M0](../VERIFIED-DEVELOPMENT-PLAN.md#m0--baseline-benchmark-and-pilot-p0)). Development tooling: optional, not part of the metamodel.

## Run

```bash
uv sync                                        # pydantic, pyyaml, pytest
python bench/bench.py list
BENCH_MODEL=sonnet python bench/bench.py run --task all --config docs \
  --agent bench/agents/claude.sh --repeat 3 --out bench/results/<name>
python bench/bench.py summarize bench/results/<name>
```

- `--agent CMD`: any command; run in the workspace with the task file as last argument, `PATH` starting with a logging `system-spec` shim, `BENCH_OUT` for optional `usage.json` (`input_tokens`, `output_tokens`). [`agents/claude.sh`](agents/claude.sh) is the Claude Code headless adapter; [`agents/apply-solution.sh`](agents/apply-solution.sh) is the reference agent the harness tests use.
- `--keep` keeps the workspace; `grade WORKSPACE --task ID` re-grades one.

## Configurations

| Config | Workspace |
|---|---|
| `code-only` | code and tests; spec and README removed |
| `docs` | plus `spec.yaml`, `spec/`, toolkit docs in `system-spec/`, `AGENTS.md` per [WIRING § 4](../WIRING.md#4-wire-into-agent-instructions) |
| `packet`, `split` | reserved for M2 (work packet) and M3 (verifier/implementer split) |

## Tasks

A task is `tasks/<id>/task.yaml` (`id`, `kind`, `base`, optional `remove`, `allowed` path globs, `prompt`), `hidden/` acceptance tests copied in only after the agent finishes, and `solution/`, a reference overlay. Prompts fix the interface; the behavior the hidden tests check comes from the spec's contract (preconditions, invariants, failure modes, `idempotent`), so the `docs` config can carry intent the `code-only` one must infer. `tests/test_bench.py` checks that every task's hidden tests fail on the base and pass with the solution, in both configs.

| Task | Kind | Spec intent checked |
|---|---|---|
| `defect-nonpositive-qty` | defect | `quantity_positive`, `stock_never_negative` |
| `feature-product-not-found` | feature | `product_not_found` → 404, `insufficient_inventory` → 409 |
| `feature-idempotent-order` | feature | `idempotent: true`, `order_paid_at_most_once` |
| `feature-customer-blocked` | feature | `customer_active` checked before reserving, `customer_blocked` → 403 |
| `replacement-inventory` | replacement | reserve-inventory contract without the predecessor source |

## Measures (per run, `results/*.json`)

`escaped` (failed hidden tests), `visible` failures, `scope_violations` (changed paths outside `allowed` and the spec), `unversioned_requirement_changes` (requirement text changed under the same version), `validator_runs`, `spec_valid` (verification stage), `usage`, `duration_s`.

## Limits

- Hidden tests and solutions are on disk in this repository; an agent with shell access could read them. For strict runs use an isolated container holding only the workspace.
- Five small Python tasks on one example: a smoke-level baseline, not a statistically strong one. Report variance; do not tune packets on these tasks (overfitting).
- Hidden tests check what the spec states; behavior the spec leaves open (e.g. the result for a non-positive quantity) is asserted only loosely (`is not True`).
- Results depend on agent, model and version; record them with each run.
