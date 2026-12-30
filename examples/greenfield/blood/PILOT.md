# Blood implementation pilot

Can an implementation language enforce a spec's contract? `reserve-inventory` from the [components example](../../components/spec/inventory.yaml), written in [Blood](https://github.com/anomalyco/blood) 0.0.28 and scoped to one in-memory component by [`spec.yaml`](spec.yaml). Optional: no language is part of the metamodel ([`MODEL-SCOPE.md`](../../../MODEL-SCOPE.md)).

> Blood is pre-alpha: breaking releases, and an ownership checker with [known gaps](https://github.com/anomalyco/blood/blob/v0.0.28/.github/SECURITY.md). Not for production.

## Run

Needs Blood 0.0.28 ([installer](https://github.com/anomalyco/blood/blob/v0.0.28/tools/install/install.sh), `--version 0.0.28`), Bash and uv. Not run in CI.

```sh
bash examples/greenfield/blood/verify.sh
```

## Mapping

| Spec | Blood | Enforced by |
|---|---|---|
| `failure_modes` | `fails { ReserveError }` | compiler: an undeclared failure is refused |
| `interface.errors` | exhaustive `match` in `http_status` | compiler: an unmapped failure mode is refused; the numbers by a test |
| dependencies | no `needs`, `caps: []` | compiler: an undeclared service call is refused |
| `postconditions` | `ensures` on `take` | run time only, on executed paths |
| contract behavior | [`Contract`](conformance_tests.blood) model, `try_conform` | test: all 120 transitions of 24 model states replayed on the real code |
| `stock_never_negative`, concurrent | [`TwoClients`](concurrency_tests.blood) model | model check: every interleaving of 2 clients |

## Planted defects

[`defects.py`](defects.py) plants 14 defects one at a time; `verify.sh` fails unless each is caught as listed.

- **Compiler (4):** undeclared failure, unmapped failure mode, undeclared dependency, sharing the inventory between tasks without a lock.
- **Tests (10):** boundary, missing checks, wrong or missing decrement, repeated key, unrecorded reservation, wrong failure, product or status code.

The defects were written with the tests, so this shows the checks work, not how many real defects they would find.

## Verification gate record

| Record | Result |
|---|---|
| Scope | `req-reserve-contract@1.0`, `req-reserve-conc@1.0`; artifact revisions are the digests in [`spec.yaml`](spec.yaml) |
| Model check | Bounds in `ev-reserve-model`. Splitting the check from the update is `Violated` ([`model.summary`](model.summary)): two retries of one key both commit |
| Correspondence | The model assumes an atomic reservation. The code holds a mutex for the whole call and the compiler refuses unlocked sharing. A test with 400 parallel calls samples real executions; linearizability is not proved |
| Not proved | Behavior beyond the bounds, the Blood compiler and runtime, HTTP, persistence. `verify`'s `Proved` means exhaustive over a finite model: `model-check` or `test` here, never `proof` |
| Outcome | Pass for the pilot; no adoption decision |

## Findings

- `ensures` accepts only functions the compiler can show terminate; a map lookup is refused. State-wide postconditions need the model instead.
- `blood --json test` reports pass or fail, not the verdict kind. The tests call `assert_proved` (`assert_ok` also accepts sampling) and print the verdict for `model.summary`.
- [`run_tests.py`](run_tests.py) converts that JSON to JUnit; [`bindings.yaml`](bindings.yaml) binds tests through the existing `--test-map`. The metamodel needed no change. `--check-report` still does not check `model-check` records; `model.summary` does that here.
- The contract does not say what happens when a key is reused with a different request, or which failure wins when several apply. The code returns the first reservation, and checks quantity, product, then stock; neither is tested or claimed.
