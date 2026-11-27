"""The one verify command: format check, lint, typecheck, tests, build, smoke test. Non-zero on any failure.

python scripts/verify.py
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable
CODE = [
    "app",
    "tools/jobkit",
    "tools/pipeline.py",
    "tools/doctor.py",
    "scripts/verify.py",
    "scripts/drive.py",
    "scripts/make_icon.py",
    "scripts/build_installer.py",
]
KIT_TESTS = ["tests/test_jobkit_dedup.py", "tests/test_jobkit_pipeline.py", "tests/test_jobkit_safety.py"]

STEPS: list[tuple[str, list[str]]] = [
    ("format check", [PY, "-m", "ruff", "format", "--check", *CODE, *KIT_TESTS]),
    ("lint", [PY, "-m", "ruff", "check", *CODE, *KIT_TESTS]),
    ("typecheck", [PY, "-m", "mypy"]),
    # CI runs on Linux and the kit is built on Windows: check both, so Windows-only code can't slip through.
    ("typecheck as Linux", [PY, "-m", "mypy", "--platform", "linux"]),
    ("typecheck as Windows", [PY, "-m", "mypy", "--platform", "win32"]),
    ("tests", [PY, "-m", "pytest", "-q", "-m", "not smoke", "app/tests", *KIT_TESTS]),
    ("build", [PY, "-m", "compileall", "-q", "app", "tools/jobkit", "tools/pipeline.py", "tools/doctor.py"]),
    ("smoke test", [PY, "-m", "pytest", "-q", "-m", "smoke", "app/tests"]),
]


def main() -> int:
    for name, cmd in STEPS:
        started = time.perf_counter()
        print(f"--> {name}", flush=True)
        result = subprocess.run(cmd, cwd=ROOT, check=False)
        took = time.perf_counter() - started
        if result.returncode != 0:
            print(f"FAILED: {name} (exit {result.returncode}, {took:.1f}s)", flush=True)
            return result.returncode
        print(f"ok: {name} ({took:.1f}s)", flush=True)
    print("verify: all steps passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
