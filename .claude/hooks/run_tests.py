"""Stop hook: run pytest when Python files changed since the last passing run.

- No .py change since the last pass -> do nothing (discussion turns stay fast).
- Tests fail -> block the stop so Claude keeps fixing.
- Three failures in a row -> let Claude stop and ask the user (the "3 tries" rule).
"""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR", Path(__file__).resolve().parents[2]))
STATE = ROOT / ".claude" / ".test-state.json"
SKIP_DIRS = {".venv", ".git", "__pycache__", ".pytest_cache", ".ruff_cache", "node_modules"}
MAX_FAILS = 3


def python_files_hash() -> str:
    digest = hashlib.sha256()
    for path in sorted(ROOT.rglob("*.py")):
        if SKIP_DIRS.intersection(path.relative_to(ROOT).parts):
            continue
        digest.update(str(path.relative_to(ROOT)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def load_state() -> dict:
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def save(passed_hash: str | None, fails: int) -> None:
    STATE.write_text(json.dumps({"passed_hash": passed_hash, "fails": fails}))


def main() -> int:
    state = load_state()
    current = python_files_hash()
    if current == state.get("passed_hash"):
        if state.get("fails"):
            save(current, 0)
        return 0

    result = subprocess.run(
        ["uv", "run", "pytest", "-q", "-x"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if result.returncode in (0, 5):  # 5 = no tests collected
        save(current, 0)
        return 0

    fails = state.get("fails", 0) + 1
    # After giving up, reset so the next round (after the user replies) gets 3 fresh tries.
    save(state.get("passed_hash"), 0 if fails >= MAX_FAILS else fails)
    tail = "\n".join((result.stdout + result.stderr).strip().splitlines()[-30:])

    if fails >= MAX_FAILS:
        print(
            f"pytest failed {fails} times in a row. Stop, report what you tried, and ask the user."
            f"\n{tail}",
            file=sys.stderr,
        )
        return 0

    print(
        json.dumps(
            {
                "decision": "block",
                "reason": f"pytest failed (attempt {fails} of {MAX_FAILS}). Fix it without "
                f"editing, loosening or deleting the test.\n{tail}",
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
