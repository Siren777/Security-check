"""Review a feature from inside its local Git repository."""
import argparse
import getpass
import json
import os
from pathlib import Path
import subprocess
import sys

from demo.feature import git, inspect_patch
from demo.review import TEACHER_QUESTIONS, ask_teacher, review_findings, verified_bundle
from factory import STATE


def display(text):
    print("".join(char if char.isprintable() or char in "\n\t" else ascii(char)[1:-1]
                  for char in text))


def review(args):
    root = Path(os.fsdecode(git(args.repo, "rev-parse", "--show-toplevel").rstrip()))
    print(f"Repository: {ascii(str(root))}", flush=True)
    if args.patch:
        patch = args.patch.read_bytes()
    else:
        base = git(root, "merge-base", "refs/heads/main", "HEAD").decode().strip()
        revisions = [base] if args.working_tree else [base, "HEAD"]
        patch = git(root, "diff", "--no-ext-diff", "--no-textconv", "--binary", "--full-index",
                    *revisions, "--")
        if args.working_tree and git(root, "ls-files", "--others", "--exclude-standard"):
            print("Untracked files are excluded. Stage new files to include them.")
        if not args.working_tree and git(root, "status", "--porcelain"):
            print("Reviewing commits only. Use --working-tree to include tracked local edits.")
    if not patch:
        raise ValueError("No feature changes to review in the selected input.")
    result = inspect_patch(root, patch, review_findings)
    for stage in result["stages"]:
        display(f"{stage['name']:8} {stage['status']:16} {stage['detail']}")
    if args.diff:
        display(patch.decode("utf-8", "replace"))
    if result["draft"]:
        display("\n" + result["draft"])
        if args.output:
            with args.output.open("x", encoding="utf-8") as file:
                file.write(result["draft"] + "\n")
    return 1 if result["findings"] or not result["draft"] else 0


def main():
    parser = argparse.ArgumentParser(prog="security-check", description=__doc__)
    commands = parser.add_subparsers(dest="command")
    check = commands.add_parser("review", help="Check the current feature against local main")
    check.add_argument("--repo", type=Path, default=Path.cwd())
    modes = check.add_mutually_exclusive_group()
    modes.add_argument("--patch", type=Path)
    modes.add_argument("--working-tree", action="store_true")
    check.add_argument("--diff", action="store_true", help="Print the reviewed patch")
    check.add_argument("--output", type=Path, help="Save the PR draft to a new Markdown file")
    commands.add_parser("history", help="Show verified demo learning results")
    ask = commands.add_parser("ask", help="Ask a general defensive question")
    ask.add_argument("topic", choices=TEACHER_QUESTIONS)
    arguments = sys.argv[1:]
    tool_root = Path(__file__).resolve().parent
    if not arguments and Path.cwd().resolve() == tool_root and not (tool_root / ".git").exists():
        if not sys.stdin.isatty():
            parser.print_help()
            return 0
        print("security check")
        print("Enter the Git repository you want to review, or press Enter to see verified demo runs.")
        target = input("Repository path: ").strip()
        arguments = ["review", "--repo", str(Path(target).expanduser())] if target else ["history"]
    args = parser.parse_args(arguments or ["review"])
    if args.command == "review":
        return review(args)
    if args.command == "ask":
        display(ask_teacher(getpass.getpass("OpenAI API key: "), args.topic))
        return 0
    for directory in sorted((STATE / "runs").glob("*/manifest.json")):
        files = verified_bundle(directory.parent)
        result = json.loads(files["learning.json"])
        print(f"{directory.parent.name}  detections {result['current_detections']} -> "
              f"{result['candidate_detections']}/20  false positives "
              f"{result['current_false_positives']} -> {result['candidate_false_positives']}/20  "
              f"adopted={result['adopt']}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as error:
        display(error.stderr.decode("utf-8", "replace").strip() or "Git command failed.")
        sys.exit(2)
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        display(str(error))
        sys.exit(2)
