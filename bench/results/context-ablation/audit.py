import ast
import hashlib
import json
import re
import shutil
import statistics
import subprocess
from collections import Counter

from run import base, dump, git, repo, root, sha

mapping = json.loads((root / "mapping.json").read_text())
docs = git("ls-tree", "-r", "--name-only", sha).decode().splitlines()
docs = [p for p in docs if p.endswith(".md")]
rows = []
reads = Counter()
byte_details = []


def tokens(t):
    return sum(
        int(usage.get(k, 0))
        for frame in t
        for usage in frame["model"].values()
        for k in ("inputTokens", "cacheReadInputTokens", "cacheCreationInputTokens")
    )


for label, id in mapping:
    out = root / id
    w = out / "workspace"
    initial = git("ls-tree", "-r", "HEAD", cwd=w).decode().splitlines()
    common = [x for x in initial if not x.endswith(".md")]
    byte_details.append(common)
    assert git("rev-list", "--count", "HEAD", cwd=w).strip() == b"1"
    t = json.loads((out / "transcript.json").read_text())
    j = json.loads((out / "judge.json").read_text())
    jinput = json.dumps(j["input"])
    assert not any(
        key in jinput
        for key in [identifier for _, identifier in mapping]
        + [
            sha,
            str(root),
            str(repo),
            "AGENTS.md",
            "MODEL-SCOPE.md",
            "preregistration",
            "condition A",
            "condition B",
            "condition C",
        ]
    )
    for i, frame in enumerate(t):
        requested = json.loads(
            re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "", frame["output"].strip())
        )
        if "read" in requested:
            assert set(requested["read"]) <= set(t[i + 1]["input"]["opened"])
        for path, content in frame["input"]["opened"].items():
            assert (
                git("show", "HEAD:" + path, cwd=w).decode().replace("\r\n", "\n")
                == content
            )
        assert set(frame["model"]) == {"claude-sonnet-5"}
    assert set(j["model"]) == {"claude-opus-5"}
    opened = list(t[-1]["input"]["opened"])
    reads.update(opened)
    source = w / base
    mutant = out / "mutant"
    shutil.copytree(
        source,
        mutant,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"),
    )
    app = mutant / "src/checkout/app.py"
    tree = ast.parse(app.read_text())
    function = next(
        f
        for f in tree.body
        if isinstance(f, ast.FunctionDef) and f.name == "place_order"
    )
    guard = next(
        stmt
        for stmt in function.body
        if isinstance(stmt, ast.If) and "customer" in ast.unparse(stmt.test)
    )
    guard.body.insert(0, ast.parse("reserve(product_id, qty)").body[0])
    app.write_text(ast.unparse(tree), encoding="utf8")
    suite = subprocess.run(
        ["uv", "run", "--project", str(repo), "python", "-m", "pytest", "-q", "tests"],
        cwd=mutant,
        check=False,
        capture_output=True,
    )
    s = json.loads((out / "score.json").read_text())
    mutation = (
        "invalid candidate tests"
        if s["candidate_suite"][0]
        else "killed"
        if suite.returncode
        else "survived"
    )
    dump(
        out / "mutation.json",
        {
            "status": mutation,
            "exit": suite.returncode,
            "stdout": suite.stdout.decode(errors="replace"),
        },
    )
    rows.append(
        {
            "condition": label,
            "anonymous_id": id,
            "commit": git("rev-parse", "HEAD", cwd=w).decode().strip(),
            "initial_tree": git("rev-parse", "HEAD^{tree}", cwd=w).decode().strip(),
            "score": s["score"],
            "probe_points": sum(p[0] == 0 for p in s["probes"]),
            "candidate_tests_exit": s["candidate_suite"][0],
            "mutation": mutation,
            "worker_input_tokens_including_cache": tokens(t),
            "explicit_reads": opened,
        }
    )
assert all(tree == byte_details[0] for tree in byte_details)
assert len({r["initial_tree"] for r in rows}) == 3
summary = {
    "prereg_sha256": hashlib.sha256(
        (root / "preregistration.txt").read_text().replace("\n", "\r\n").encode()
    ).hexdigest(),
    "rows": rows,
    "explicit_read_run_counts": reads,
    "never_explicitly_opened": sorted(set(docs) - set(reads)),
    "injected": "Root instruction each condition. In A, six skill descriptions and their paths. Catalog supplied each round; no other Markdown bodies requested.",
    "median": {
        l: statistics.median(r["score"] for r in rows if r["condition"] == l)
        for l in "ABC"
    },
}
dump(root / "scorecard.json", summary)
for row in rows:
    print(
        row["condition"],
        row["score"],
        row["mutation"],
        row["worker_input_tokens_including_cache"],
    )
