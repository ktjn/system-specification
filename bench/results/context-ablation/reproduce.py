import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(
        description="Repeat the registered nine-run agent context ablation."
    )
    parser.add_argument(
        "output",
        type=Path,
        help="New, external directory for workspaces and private transcripts.",
    )
    args = parser.parse_args()
    scripts = Path(__file__).resolve().parent
    repo = scripts.parents[2]
    output = args.output.resolve()
    if output.is_relative_to(repo) or output.exists():
        parser.error("Choose a new directory outside the checkout.")
    output.mkdir(parents=True)
    shutil.copyfile(scripts / "preregistration.txt", output / "preregistration.txt")
    env = dict(os.environ, ABLATION_OUTPUT=str(output), PYTHONDONTWRITEBYTECODE="1")
    for step in ("run.py", "grade.py", "audit.py"):
        subprocess.run([sys.executable, str(scripts / step)], check=True, env=env)
    print(output / "scorecard.json")


if __name__ == "__main__":
    main()
