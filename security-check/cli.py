"""Review a feature from inside its local Git repository."""
import argparse
import ast
import getpass
import json
import os
import shlex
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
    snapshot_if_clean = False
    arguments = sys.argv[1:]
    tool_root = Path(__file__).resolve().parent
    if not arguments and Path.cwd().resolve() == tool_root:
        if not sys.stdin.isatty():
            parser.print_help()
            return 0
        print("security check")
        print("Enter a repository path to review code. Type chat for local Qwen, demo for the sample pipeline, or history for past runs.")
        while True:
            try:
                target = input("Path or command [history]: ").strip()
            except EOFError:
                return 0
            command = target.casefold().rstrip(".")
            if command in ("", "history", "press enter for history", "demo", "chat"):
                arguments = [command if command in {"demo", "chat"} else "history"]
                break
            try:
                if target.split(maxsplit=1)[0] == "cd":
                    words = shlex.split(target)[1:]
                    if words[:1] == ["--"]:
                        words = words[1:]
                    if len(words) != 1:
                        raise ValueError("Enter one folder path after cd. Quote paths containing spaces.")
                    target = words[0]
                elif target.startswith(("'", '"')):
                    words = shlex.split(target)
                    if len(words) != 1:
                        raise ValueError("Enter one folder path.")
                    target = words[0]
                path = Path(target).expanduser()
                if not path.is_dir() and path.parts and path.parts[0].lower() == "desktop":
                    path = Path.home().joinpath("Desktop", *path.parts[1:])
                if not path.is_dir():
                    raise ValueError("Folder not found. Enter an existing repository path.")
                git(path, "rev-parse", "--show-toplevel")
            except (ValueError, RuntimeError) as error:
                display(str(error))
                continue
            except subprocess.CalledProcessError:
                print("This folder is outside a Git working tree. Choose a repository folder.")
                continue
            snapshot_if_clean = True
            arguments = ["review", "--repo", str(path)]
            break
    args = parser.parse_args(arguments or ["review"])
    if args.command in {"chat", "train-local", "train-teacher", "train-classifier"}:
        runtime = STATE / "mlx-env" / "bin" / "python"
        worker = Path(__file__).with_name("local_qwen.py")
        command = [str(runtime), str(worker), args.command]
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
        return review(args, snapshot_if_clean)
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
