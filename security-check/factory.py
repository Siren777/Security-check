"""Run the defensive demo or approve an exact local review bundle."""

import argparse
import ast
import difflib
import hashlib
import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from security import BASELINE, evaluate, score, static_review, train

ROOT = Path(__file__).resolve().parent
STATE = ROOT / ".factory"
EVALUATION_SHA256 = "c5981a28619c42a3541412ff3a63841c0b1479bbeb2d2a3f19dd2036a9415f0a"

# Source-only example for static review. The demo server uses the reviewed implementation.
BEFORE = """connection.execute(f"SELECT id FROM posts WHERE body LIKE '{pattern}'")"""


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def learn(before, after):
    evaluation_data = (ROOT / "evaluation.json").read_bytes()
    if digest(evaluation_data) != EVALUATION_SHA256:
        raise ValueError("The locked evaluation set has changed")
    with closing(sqlite3.connect(STATE / "learning.sqlite3")) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS fixes (before TEXT, after TEXT, UNIQUE(before, after))")
        db.execute("CREATE TABLE IF NOT EXISTS active_model (id INTEGER PRIMARY KEY, model TEXT)")
        db.execute("INSERT OR IGNORE INTO fixes VALUES (?, ?)", (before, after))
        cases = [(source, issue) for pair in db.execute("SELECT before, after FROM fixes")
                 for source, issue in zip(pair, (True, False))]
        active = db.execute("SELECT model FROM active_model WHERE id = 1").fetchone()
        current = json.loads(active[0]) if active else BASELINE
        candidate = train(cases)
        result = evaluate(json.loads(evaluation_data), current, candidate,
                          {source for source, _ in cases})
        if result["adopt"]:
            db.execute("INSERT OR REPLACE INTO active_model VALUES (1, ?)", (json.dumps(candidate),))
        return {**result, "verified_fixes": len(cases) // 2,
                "evaluation_sha256": EVALUATION_SHA256,
                "prior_model_review": {
                    "static_example_flagged": score(current, before),
                    "reviewed_search_flagged": score(current, after),
                },
                "active_model": candidate if result["adopt"] else current}


def run():
    run_id = str(uuid4())
    bundle = STATE / "runs" / run_id
    bundle.mkdir(parents=True, mode=0o700)
    print(f"Spec | Keyword search with public and owner-only visibility | {run_id}", flush=True)

    sources = {name: (ROOT / name).read_text(encoding="utf-8")
               for name in ("demo/__init__.py", "demo/app.py", "demo/review.py", "demo/feature.py", "demo/templates/review.html",
                            "demo/templates/search.html", "demo/static/review.js",
                            "demo/static/review.css", "test_demo.py")}
    print("Build | Load reviewed feature files", flush=True)
    diff = "".join(
        "".join(difflib.unified_diff([], source.splitlines(keepends=True),
                                     "/dev/null", f"b/{name}"))
        for name, source in sources.items() if source
    )
    (bundle / "feature.diff").write_text(diff, encoding="utf-8")

    print("Test | Run search regression suite", flush=True)
    tests = subprocess.run([sys.executable, "-m", "unittest", "-v", "test_demo"],
                           cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=30, text=True)
    (bundle / "tests.txt").write_text(tests.stdout, encoding="utf-8")
    if tests.returncode:
        raise ValueError(f"Regression tests failed. See {bundle / 'tests.txt'}")
    if any((ROOT / name).read_text(encoding="utf-8") != source for name, source in sources.items()):
        raise ValueError("Feature files changed during the test run")

    print("Security | Review SQL and record the verified change", flush=True)
    source = sources["demo/app.py"]
    before_findings = static_review(BEFORE)
    findings = static_review(source)
    write_json(bundle / "security.json", {"static_example": before_findings, "app": findings})
    if not before_findings or findings:
        raise ValueError("The static review gate failed")
    search = next(node for node in ast.walk(ast.parse(source))
                  if isinstance(node, ast.FunctionDef) and node.name == "visible_posts")
    execute, = [node for node in ast.walk(search) if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute) and node.func.attr == "execute"]
    learning = learn(BEFORE, ast.get_source_segment(source, execute))
    write_json(bundle / "learning.json", learning)

    print("Ship | Prepare local draft for human review", flush=True)
    (bundle / "PR.md").write_text(
        "# Add keyword search for visible posts\n\n"
        "Search public posts and the signed-in viewer’s own posts. Bind SQL parameters "
        "and escape literal LIKE wildcards.\n\n"
        "## Verification\n\n"
        "- [Feature diff](feature.diff)\n"
        "- [Passing regression tests](tests.txt)\n"
        "- [Static SQL review](security.json)\n"
        "- [Local model comparison](learning.json)\n\n"
        "Status: awaiting human review.\n", encoding="utf-8")
    write_json(bundle / "manifest.json", {
        name: digest((bundle / name).read_bytes())
        for name in ("feature.diff", "tests.txt", "security.json", "learning.json", "PR.md")
    })
    print(bundle)


def approve(run_id, reviewer):
    bundle = STATE / "runs" / str(UUID(run_id))
    manifest = json.loads((bundle / "manifest.json").read_bytes())
    expected = {"feature.diff", "tests.txt", "security.json", "learning.json", "PR.md"}
    if set(manifest) != expected or any(
            digest((bundle / name).read_bytes()) != checksum for name, checksum in manifest.items()):
        raise ValueError("Review bundle has changed")
    with (bundle / "approval.json").open("x", encoding="utf-8") as record:
        json.dump({"reviewer": reviewer, "approved_at": datetime.now(timezone.utc).isoformat(),
                   "artifacts": manifest}, record, indent=2)
        record.write("\n")
    print(bundle / "approval.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("run")
    approval = commands.add_parser("approve")
    approval.add_argument("run_id")
    approval.add_argument("--reviewer", required=True)
    args = parser.parse_args()
    try:
        STATE.mkdir(exist_ok=True, mode=0o700)
        if args.command == "run":
            run()
        else:
            if not args.reviewer.strip():
                parser.error("--reviewer must be nonempty")
            approve(args.run_id, args.reviewer.strip())
    except (OSError, ValueError, sqlite3.Error, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"Stopped: {error}\n")


if __name__ == "__main__":
    main()
