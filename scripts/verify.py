"""Compile the code, check documentation links and run every automated test.

Used locally and by .github/workflows/ci.yml. Exits non-zero if a step fails.
"""

from __future__ import annotations

import compileall
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIRS = ("Test", "scripts")
DOC_PATTERNS = ("*.md", "docs/**/*.md", "Test/*.md", ".codex/**/*.md")


def compile_sources():
    # Every step must run, so do not short-circuit on the first failure.
    results = [compileall.compile_dir(ROOT, maxlevels=0, quiet=1, force=True)]
    results += [compileall.compile_dir(ROOT / name, quiet=1, force=True) for name in SOURCE_DIRS]
    return all(results)


def check_doc_links():
    broken = []
    for pattern in DOC_PATTERNS:
        for document in ROOT.glob(pattern):
            for target in re.findall(r"\]\(([^)#\s]+)", document.read_text(encoding="utf-8")):
                if "://" in target or target.startswith("mailto:"):
                    continue
                if not (document.parent / target).exists():
                    broken.append(f"{document.relative_to(ROOT)}: {target}")
    for item in broken:
        print(f"Broken link: {item}")
    return not broken


def run_tests():
    return subprocess.run([sys.executable, str(ROOT / "Test" / "run_tests.py")], cwd=ROOT).returncode == 0


def main():
    steps = [("Compile", compile_sources), ("Documentation links", check_doc_links), ("Tests", run_tests)]
    failed = []
    for name, step in steps:
        print(f"== {name}", flush=True)
        if not step():
            failed.append(name)
    print(f"FAILED: {', '.join(failed)}" if failed else "All checks passed.")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
