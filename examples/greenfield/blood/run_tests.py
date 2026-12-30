"""Run `blood test`, write a JUnit report and print the model verdicts the tests emit with `dbg`."""
import json, os, re, subprocess, sys
import xml.etree.ElementTree as ET


def blood(*args, cwd="."):
    p = subprocess.run(["blood", "--json", *args], cwd=cwd, capture_output=True, text=True, timeout=300,
                       env={**os.environ, "BLOOD_NO_VERDICT_CACHE": "1"})
    try: return p.returncode, json.loads(p.stdout)
    except json.JSONDecodeError: raise SystemExit(f"blood {' '.join(args)}: no JSON report (exit {p.returncode})\n{p.stdout}{p.stderr}")


def main(junit):
    code, report = blood("test", "--show-output")
    suite, verdicts = ET.Element("testsuite", name="blood"), []
    for c in report["choices"]:
        seen = c["observation"]
        case = ET.SubElement(suite, "testcase", classname=c["path"], name=c["name"], file=c["path"])
        if c["refusal"] or seen["stop"] != "Complete": ET.SubElement(case, "failure", message=c["refusal"] or seen["detail"] or seen["stop"])
        verdicts += re.findall(r"^\S+\.blood:\d+: (.*)$", seen["stderr"], re.M)
    ET.ElementTree(suite).write(junit, encoding="unicode")
    print("\n".join(sorted(verdicts)))
    # Any refused, skipped or cached test means the report is not a complete fresh run.
    if code or not report["ok"] or report["refused"] or report["skipped"] or report["cached"] or report["passed"] != len(report["choices"]):
        raise SystemExit(f"blood test failed: {json.dumps({k: report[k] for k in ('refusals', 'passed', 'failed', 'skipped', 'refused', 'cached')})}")


if __name__ == "__main__": main(sys.argv[1])
