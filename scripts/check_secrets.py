"""Fail when detect-secrets finds a secret that is not already in .secrets.baseline.

Findings are compared by file and hash, so a moved line or a new timestamp in the
baseline does not fail the build. Only a genuinely new finding does.
"""
import json
import subprocess
import sys

BASELINE = ".secrets.baseline"
EXCLUDE = (
    r"(^|/)(\.git|\.venv|venv|__pycache__|\.pytest_cache|\.ruff_cache|htmlcov)/"
    r"|\.secrets\.baseline$"
)


def keys(report):
    return {(f, item["hashed_secret"]) for f, items in report["results"].items() for item in items}


def main() -> int:
    command = [sys.executable, "-m", "detect_secrets", "scan"]
    # --all-files makes the result the same inside and outside a git checkout. Without it
    # detect-secrets scans only the files git tracks, and so it scans nothing in a folder
    # that is not a repository, which would be a pass that proved nothing.
    command += ["--all-files", "--exclude-files", EXCLUDE]
    scan = subprocess.run(command, capture_output=True, text=True, check=True)
    with open(BASELINE, encoding="utf-8") as fh:
        known = keys(json.load(fh))
    new = sorted(keys(json.loads(scan.stdout)) - known)
    for filename, digest in new:
        print(f"new secret candidate in {filename} (hash {digest[:8]})")
    if new:
        print("review the findings, then audit them into .secrets.baseline or remove them")
        return 1
    print("no new secrets")
    return 0


if __name__ == "__main__":
    sys.exit(main())
