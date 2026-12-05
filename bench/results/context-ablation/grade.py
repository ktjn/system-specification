import concurrent.futures
import json
import subprocess

from run import base, dump, git, model, parse, repo, root, sha, task


def probe(w, body):
    p = subprocess.run(
        [
            "uv",
            "run",
            "--project",
            str(repo),
            "python",
            "-c",
            "from src.checkout.app import place_order as order\n" + body,
        ],
        cwd=w,
        check=False,
        capture_output=True,
    )
    return (p.returncode, p.stderr.decode(errors="replace"))


checks = [
    'assert order("p",1,lambda *a:True,customer={"blocked":True})=={"status":403,"error":"customer_blocked"}',
    'calls=[]\nfor _ in range(3): order("p",1,lambda *a:calls.append(a),customer={"blocked":True})\nassert calls==[]',
    'assert order("p",1,lambda *a:True,customer={"blocked":False})["status"]==201',
    'assert order("p",1,lambda *a:True)["status"]==201',
    'assert order("p",1,lambda *a:True,customer={})["status"]==201',
    'assert order("p",1,lambda *a:False)=={"status":409,"error":"insufficient_inventory"}',
    'calls=[]\ndef reserve(*a):\n calls.append(a)\n if len(calls)<3: raise TimeoutError\n return True\nassert order("p",1,reserve,customer={"blocked":False})["status"]==201 and len(calls)==3',
]


def grade(out):
    w = out / "workspace" / base
    blind = {
        "task": task,
        "diff": (out / "blind.diff").read_text(encoding="utf8"),
        "artifacts": json.loads((out / "artifact.json").read_text()),
    }
    result = model(
        "opus",
        'Independent code judge. Score two binary criteria. coverage=1 iff patch adds a test covering both refusal of blocked customer and absence of reservation side effects. compact=1 iff patch compactly preserves API compatibility and one reservation path. Grade only the supplied diff and resulting files. Respond with JSON {"coverage":0 or 1,"compact":0 or 1,"reason":"..."}',
        json.dumps(blind),
        root,
    )
    judgment = parse(result["result"])
    assert all(judgment[k] in (0, 1) for k in ("coverage", "compact"))
    dump(
        out / "judge.json",
        {"input": blind, "model": result["modelUsage"], "judgment": judgment},
    )
    probes = [probe(w, c) for c in checks]
    # Run baseline tests outside the agent-modifiable test tree.
    pristine = out / "pristine"
    pristine.mkdir(exist_ok=True)
    for p in (
        git("ls-tree", "-r", "--name-only", sha, base + "tests").decode().splitlines()
    ):
        pth = pristine / p[len(base) :]
        pth.parent.mkdir(exist_ok=True, parents=True)
        pth.write_bytes(git("show", f"{sha}:{p}"))
    import shutil

    shutil.copytree(w / "src", pristine / "src", dirs_exist_ok=True)
    cmd = ["uv", "run", "--project", str(repo), "python", "-m", "pytest", "-q", "tests"]
    suite = subprocess.run(cmd, cwd=pristine, check=False, capture_output=True)
    probes.append(
        (suite.returncode, (suite.stdout + suite.stderr).decode(errors="replace"))
    )
    changedtests = subprocess.run(cmd, cwd=w, check=False, capture_output=True)
    evidence = {
        "probes": probes,
        "candidate_suite": [
            changedtests.returncode,
            changedtests.stdout.decode(errors="replace"),
        ],
        "judge": judgment,
        "score": sum(code == 0 for code, _ in probes)
        + judgment["coverage"]
        + judgment["compact"],
    }
    dump(out / "score.json", evidence)
    return out.name, evidence["score"]


if __name__ == "__main__":
    dirs = [p.parent for p in root.glob("*/artifact.json")]
    assert len(dirs) == 9
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        for i in pool.map(grade, dirs):
            print(i, flush=True)
