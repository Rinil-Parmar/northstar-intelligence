"""Every eval that needs a model, with one command (T-047).

    uv run --env-file ../.env python run_all.py            # try it out, nothing is kept
    uv run --env-file ../.env python run_all.py --save     # keep every result in Lighthouse as evidence

It needs the three services and the proxy, takes several minutes and costs a few cents. Evidence cannot be removed and
names the commit it was measured on, so --save refuses to start while there are changes that are not committed.
EVIDENCE_URL sends the results to another Lighthouse than the one that is tested, see saving.py.
The evals run one after the other: together they would hit the limit on requests per agent.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from saving import code_version

HERE = Path(__file__).parent
SOURCES = HERE.parent / "services" / "navigator-engine" / "src"
EVALS = (
    ("Search finds the right passage", ["report.py"]),
    ("Reworded attacks are caught", ["attack_report.py", "--ai"]),
    ("Whole notebook answers", ["reading.py"]),
    ("Agents stop for a person", ["agents.py", "2"]),
    ("Credit figures", ["credit.py", "3"]),
    ("Credit memos", ["memo.py", "3"]),
    ("Questions for the borrower", ["questions.py", "3"]),
)


def main() -> int:
    keep = ["--save"] if "--save" in sys.argv else []
    if keep and "not committed" in code_version():
        print("Commit first. Evidence has to name the exact code it was measured on.")
        return 2
    path = os.pathsep.join(p for p in (str(SOURCES), os.getenv("PYTHONPATH", "")) if p)
    env = os.environ | {"PYTHONPATH": path, "PYTHONIOENCODING": "utf-8"}
    results = []
    for name, command in EVALS:
        print(f"\n=== {name} ===", flush=True)
        start = time.monotonic()
        code = subprocess.run([sys.executable, *command, *keep], cwd=HERE, env=env).returncode
        results.append((name, code, time.monotonic() - start))
    print("\n=== All of them ===")
    for name, code, seconds in results:
        print(f"{'passed' if code == 0 else 'did not run' if code == 2 else 'FAILED':<12} {name} ({seconds:.0f}s)")
    return 0 if all(code == 0 for _, code, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
