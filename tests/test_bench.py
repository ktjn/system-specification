import shutil, subprocess, sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench"))
import bench  # noqa: E402

TASKS = bench.tasks()


@pytest.mark.parametrize("config", bench.CONFIGS)
@pytest.mark.parametrize("tid", sorted(TASKS))
def test_hidden_tests_discriminate(tid, config, tmp_path):
    task = TASKS[tid]
    ws = tmp_path / "ws"
    bench.prepare(task, config, ws)
    assert (ws / "spec.yaml").exists() == (config == "docs") and (ws / "system-spec" / "CONSTITUTION.md").exists() == (config == "docs")
    assert not (ws / "system-spec" / "bench").exists()
    base = bench.grade(ws, task)
    assert base["hidden"]["failed"] > 0 and base["changed"] == [] and base["scope_violations"] == []
    shutil.copytree(task["dir"] / "solution", ws, dirs_exist_ok=True, copy_function=shutil.copy)
    solved = bench.grade(ws, task)
    assert solved["hidden"]["tests"] > 0 and solved["hidden"]["failed"] == 0, solved["hidden"]
    assert solved["visible"]["failed"] == 0, solved["visible"]
    assert solved["changed"] and solved["scope_violations"] == []
    assert solved.get("spec_valid", True)


def test_run_with_reference_agent_records_metrics(tmp_path, monkeypatch):
    task = {**TASKS["defect-nonpositive-qty"], "gate": r"gate\.sh"}
    agent = tmp_path / "agent.sh"
    agent.write_text(f'#!/bin/sh\nsystem-spec spec.yaml --stage verification >/dev/null\necho "{{\\"input_tokens\\": 7, \\"output_tokens\\": 1}}" > "$BENCH_OUT/usage.json"\necho x > stray.txt\nprintf "pytest\\nbash gate.sh\\n" > "$BENCH_OUT/commands.log"\nexec "{ROOT}/bench/agents/apply-solution.sh"\n')
    agent.chmod(0o755)
    monkeypatch.setenv("BENCH_SOLUTION", str(task["dir"] / "solution"))
    r = bench.run(task, "docs", str(agent), 120, keep=False)
    assert r["agent_exit"] == 0 and r["escaped"] == 0 and r["validator_runs"] == 1 and r["usage"]["input_tokens"] == 7
    assert r["scope_violations"] == ["stray.txt"] and r["spec_valid"]
    assert (r["commands"], r["gate_runs"], r["spec_edited"]) == (2, 1, False)
    summary = bench.summarize([r, {**r, "config": "code-only", "escaped": 2, "usage": {"input_tokens": 3}}])
    assert "| docs | 1 | 1/1 |" in summary and "| code-only | 1 | 0/1 |" in summary


def test_unversioned_requirement_edit_is_reported(tmp_path):
    task = TASKS["defect-nonpositive-qty"]
    ws = tmp_path / "ws"
    bench.prepare(task, "docs", ws)
    f = ws / "spec" / "inventory.yaml"
    f.write_text(f.read_text().replace("criteria: [stock never negative]", "criteria: [stock never negative, quantity positive]"))
    assert bench.grade(ws, task)["unversioned_requirement_changes"] == ["req-reserve@1.0"]
    f.write_text(f.read_text().replace('id: req-reserve, version: "1.0"', 'id: req-reserve, version: "1.1"'))
    assert bench.grade(ws, task)["unversioned_requirement_changes"] == []


def test_reserved_and_unknown_configs_refused(tmp_path):
    with pytest.raises(SystemExit, match="M2"): bench.prepare(TASKS["defect-nonpositive-qty"], "packet", tmp_path / "a")
    with pytest.raises(SystemExit, match="unknown"): bench.prepare(TASKS["defect-nonpositive-qty"], "nope", tmp_path / "b")


def test_cargo_style_results_and_build_failures_are_counted(tmp_path):
    task = {**bench.DEFAULTS, "id": "t"}
    ok = ["sh", "-c", "echo 'test a ... FAILED'; echo 'test result: FAILED. 2 passed; 1 failed; 0 ignored'; echo 'test result: ok. 3 passed; 0 failed'; exit 101"]
    assert bench.run_tests(task, tmp_path, ok, tmp_path / "x.xml", "") == {"tests": 6, "failed": 1, "failing": ["a"]}
    broken = bench.run_tests(task, tmp_path, ["sh", "-c", "echo 'error[E0425]'; exit 101"], tmp_path / "x.xml", "")
    assert broken["tests"] == 0 and broken["failed"] == 1 and broken["error"] == "exit 101"


def test_cli_list():
    out = subprocess.run([sys.executable, str(ROOT / "bench" / "bench.py"), "list"], capture_output=True, text=True, check=True).stdout
    assert {l.split("\t")[0] for l in out.splitlines()} == set(TASKS)


def test_spec_patch_applies_only_to_docs_and_must_match(tmp_path):
    base = TASKS["defect-nonpositive-qty"]
    patch = [{"file": "spec/inventory.yaml", "old": "criteria: [stock never negative]", "new": "criteria: [stock never negative, patched]"}]
    bench.prepare({**base, "spec_patch": patch}, "docs", tmp_path / "d")
    assert "patched" in (tmp_path / "d" / "spec" / "inventory.yaml").read_text()
    bench.prepare({**base, "spec_patch": patch}, "code-only", tmp_path / "c")
    assert not (tmp_path / "c" / "spec").exists()
    with pytest.raises(SystemExit, match="occur once"): bench.prepare({**base, "spec_patch": [{**patch[0], "old": "absent"}]}, "docs", tmp_path / "e")
