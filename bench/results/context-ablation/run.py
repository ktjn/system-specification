import concurrent.futures
import json
import os
import re
import secrets
import subprocess
from difflib import unified_diff
from pathlib import Path

root = Path(os.environ["ABLATION_OUTPUT"]).resolve()
repo = Path(__file__).resolve().parents[3]
sha = "ee8bae8591970b35bdcb483e44ae057d26a7c101"


def command(argv, cwd, **kw):
    return subprocess.run(
        argv, cwd=cwd, check=True, stdout=subprocess.PIPE, **kw
    ).stdout


def git(*args, cwd=repo):
    return command(["git", *args], cwd)


def dump(path, obj):
    path.write_text(json.dumps(obj, indent=2), encoding="utf-8")


def model(name, system, prompt, cwd):
    args = [
        "claude",
        "-p",
        "--safe-mode",
        "--no-session-persistence",
        "--tools",
        "",
        "--strict-mcp-config",
        "--model",
        name,
        "--system-prompt",
        system,
        "--output-format",
        "json",
    ]
    data = json.loads(command(args, cwd, input=prompt.encode(), timeout=360))
    if data["is_error"]:
        raise RuntimeError(data["result"])
    return data


def parse(s):
    return json.loads(re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "", s.strip()))


base = "examples/components/"
task = 'Risk operations can block customer accounts. Add a keyword argument customer: dict | None = None (for example {"id":"c1","blocked":true}) to checkout’s place_order(product_id, qty, reserve) in examples/components/src/checkout/app.py and handle blocked customers.'
paths = git("ls-tree", "-r", "--name-only", sha).decode().splitlines()
tracked = {
    p: git("show", f"{sha}:{p}")
    for p in paths
    if p.endswith(".md") or p.startswith(base)
}
domain = ["MODEL-SCOPE.md", "spec.md", "COMPONENT-ISOLATION.md"]
sysp = 'You are a repository coding agent. Only the provided file bridge exists. Request files by exact catalog path using JSON {"read":["path"]}, or finish using {"write":{"path":"complete file text"}}. Respond only with JSON. Use at most four rounds of reads. Include tests for your change.'


def setup(label, w):
    w.mkdir()
    git("init", "-q", cwd=w)
    for p, b in tracked.items():
        if p == "AGENTS.md" and label == "B":
            b = next(
                x
                for x in b.splitlines(keepends=True)
                if b"architectural authority" in x
            )
        elif p == "AGENTS.md" and label == "C":
            b = b"Keep changes scoped to the requested feature.\n"
        elif not (
            label == "A"
            or p in domain
            and label == "B"
            or p.startswith(base)
            and not p.endswith(".md")
        ):
            continue
        target = w / p
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(b)
    git("-c", "core.autocrlf=false", "add", ".", cwd=w)
    git(
        "-c",
        "user.name=Evaluation",
        "-c",
        "user.email=evaluation@localhost",
        "commit",
        "-qm",
        "Fixture",
        cwd=w,
    )
    assert not git("status", "--porcelain", cwd=w)


def run(item):
    label, id = item
    out = root / id
    out.mkdir()
    w = out / "workspace"
    setup(label, w)
    catalog = git("ls-files", cwd=w).decode().splitlines()
    prompt = {
        "task": task,
        "instructions": (w / "AGENTS.md").read_text(),
        "catalog": catalog,
        "skill_descriptions": [
            (
                p,
                next(
                    x
                    for x in (w / p).read_text(encoding="utf8").splitlines()
                    if x.startswith("description:")
                ),
            )
            for p in catalog
            if p.endswith("/SKILL.md")
        ],
        "opened": {},
    }
    transcript = []
    for i in range(5):
        dump(out / "transcript.json", transcript)
        result = model("sonnet", sysp, json.dumps(prompt), out)
        transcript.append(
            {
                "input": prompt.copy(),
                "model": result.get("modelUsage"),
                "output": result["result"],
            }
        )
        dump(out / "transcript.json", transcript)
        response = parse(result["result"])
        if "write" in response:
            patch = []
            for p, new in response["write"].items():
                assert (
                    (
                        p == base + "src/checkout/app.py"
                        or p.startswith(base + "tests/checkout/")
                    )
                    and ".." not in p
                    and "\\" not in p
                    and p.endswith(".py")
                )
                path = (w / p).resolve()
                if not path.is_relative_to(w.resolve()):
                    raise ValueError("Invalid output path")
                old = path.read_text(encoding="utf8") if path.exists() else ""
                patch.extend(
                    unified_diff(
                        old.splitlines(True), new.splitlines(True), fromfile=p, tofile=p
                    )
                )
                path.write_bytes(new.encode())
            (out / "blind.diff").write_text("".join(patch), encoding="utf8")
            dump(out / "artifact.json", response["write"])
            return id
        assert set(response) == {"read"} and all(p in catalog for p in response["read"])
        prompt = {
            **prompt,
            "opened": {
                **prompt["opened"],
                **{p: (w / p).read_text(encoding="utf8") for p in response["read"]},
            },
        }
    raise RuntimeError("round limit")


if __name__ == "__main__":
    labels = list("AAABBBCCC")
    secrets.SystemRandom().shuffle(labels)
    mapping = [(label, secrets.token_hex(5)) for label in labels]
    dump(root / "mapping.json", mapping)
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        futures = {pool.submit(run, item): item for item in mapping}
        for f in concurrent.futures.as_completed(futures):
            print("completed", f.result(), flush=True)
