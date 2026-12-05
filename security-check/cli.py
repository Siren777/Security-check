"""Review a feature from inside its local Git repository."""
import argparse
import ast
import getpass
import json
import os
from pathlib import Path
import subprocess
import sys

from demo.feature import git, inspect_patch
from demo.review import TEACHER_QUESTIONS, ask_teacher, review_findings, verified_bundle
from factory import STATE, run as run_demo


def teacher_key():
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if key:
        return key
    settings = Path(__file__).resolve().with_name(".env")
    if settings.is_file():
        for line in settings.read_text(encoding="utf-8").splitlines():
            name, separator, value = line.partition("=")
            if separator and name.strip() == "OPENAI_API_KEY":
                key = value.strip()
                if len(key) >= 2 and key[0] == key[-1] and key[0] in {"'", '"'}:
                    key = key[1:-1]
                if key:
                    return key
    return getpass.getpass("OpenAI API key: ")


def display(text):
    print("".join(char if char.isprintable() or char in "\n\t" else ascii(char)[1:-1]
                  for char in text))


def review_snapshot(folder):
    commit = git(folder, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    display(f"No feature diff. Reviewing committed Python files in {folder.resolve()} at {commit[:12]}.")
    entries = git(folder, "ls-tree", "-rz", commit, "--", ".")
    checked = findings = 0
    for entry in entries.split(b"\0"):
        if not entry:
            continue
        metadata, raw_path = entry.split(b"\t", 1)
        mode, _, oid = metadata.split()
        if mode not in (b"100644", b"100755") or not raw_path.endswith(b".py"):
            continue
        path = os.fsdecode(raw_path)
        checked += 1
        if int(git(folder, "cat-file", "-s", oid)) > 512_000:
            display(f"{path}: exceeds the static review size limit.")
            findings += 1
            continue
        source = git(folder, "cat-file", "blob", oid)
        try:
            results = review_findings(ast.parse(source), source)
        except (SyntaxError, ValueError, RecursionError) as error:
            results = [(getattr(error, "lineno", None) or "?", "Unable to parse Python source.")]
        for line, message in results:
            display(f"{path}:{line}  {message}")
        findings += len(results)
    print(f"Python files inspected: {checked}. Findings or incomplete checks: {findings}.")
    return 1 if findings else 0


def review(args, snapshot_if_clean=False):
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
        if not args.working_tree and git(root, "status", "--porcelain", "--untracked-files=no"):
            print("Reviewing commits only. Use --working-tree to include tracked local edits.")
    if not patch:
        if snapshot_if_clean:
            return review_snapshot(args.repo)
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
    commands.add_parser("demo", help="Run the bundled demo pipeline")
    commands.add_parser("history", help="Show verified demo learning results")
    ask = commands.add_parser("ask", help="Ask a general defensive question")
    ask.add_argument("topic", choices=TEACHER_QUESTIONS)
    chat = commands.add_parser("chat", help="Talk to local Qwen or review a source file")
    chat.add_argument("prompt", nargs="?")
    chat.add_argument("--file", type=Path, help="Include a local text file in the conversation")
    commands.add_parser("train-local", help="Train and evaluate a local Qwen LoRA adapter")
    commands.add_parser("train-teacher", help="Generate public SQLite lessons with OpenAI, verify, and train locally")
    commands.add_parser("train-classifier", help="Train on externally generated, verified SQL classifications")
    build = commands.add_parser("build", help="Generate a feature from a prepared prompt using local Qwen")
    inputs = build.add_mutually_exclusive_group()
    inputs.add_argument("prompt", nargs="?")
    inputs.add_argument("--prompt-file", type=Path)
    build.add_argument("--repo", type=Path, help="Target repository (defaults to the bundled demo when launched from the tool root)")
    build.add_argument("--context", action="append", default=[], metavar="TRACKED_PATH")
    build.add_argument("--max-tokens", type=int, default=4096, help="Feature output budget (1 to 8192)")
    build.add_argument("--check", action="store_true", help="Review the generated changes immediately")
    args = parser.parse_args(sys.argv[1:] or ["build"])
    if args.command in {"chat", "build", "train-local", "train-teacher", "train-classifier"}:
        runtime = STATE / "mlx-env" / "bin" / "python"
        worker = Path(__file__).with_name("local_qwen.py")
        command = [str(runtime), str(worker), args.command]
        if args.command == "build":
            command.extend(sys.argv[2:])
        if args.command == "train-classifier":
            from classification_lessons import generate
            command = [str(runtime), str(worker), "classifications", str(generate(teacher_key()))]
        if args.command == "train-teacher":
            from public_teacher import prepare
            command = [str(runtime), str(worker), "train-local", str(prepare(teacher_key()))]
        if args.command == "chat":
            if args.file:
                command.extend(["--file", str(args.file.resolve())])
            if args.prompt:
                command.append(args.prompt)
        env = {**os.environ, "HF_HUB_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1",
               "HF_HOME": str(STATE / "hf-cache"), "TOKENIZERS_PARALLELISM": "false"}
        # Prefer Metal whenever available. The local CPU build supports headless sessions.
        probe = subprocess.run([str(runtime), "-c", "import mlx.core"], env=env, capture_output=True)
        if probe.returncode and (STATE / "mlx-cpu" / "libmlx.dylib").is_file():
            env["DYLD_LIBRARY_PATH"] = str(STATE / "mlx-cpu")
        return subprocess.run(command, env=env).returncode
    if args.command == "review":
        return review(args)
    if args.command == "demo":
        run_demo()
        return 0
    if args.command == "ask":
        display(ask_teacher(teacher_key(), args.topic))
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
