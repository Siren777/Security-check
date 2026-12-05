"""Generate proposed feature files with local Qwen and review them in a Git worktree."""
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
from uuid import uuid4


def git(root, *args):
    return subprocess.check_output(["git", "-c", "core.hooksPath=/dev/null", "-C", str(root), *args],
                                   text=True).rstrip("\n")


def destination(root, name):
    if not isinstance(name, str) or not name or any(ord(c) < 32 for c in name):
        raise ValueError("Invalid output filename.")
    path = PurePosixPath(name)
    if path.is_absolute() or any(p.startswith(".") for p in name.split("/")) or "\\" in name:
        raise ValueError(f"Unsafe output path: {name!r}")
    dest = root / path
    if dest.resolve() != dest or root not in dest.parents:
        raise ValueError(f"Output crosses a symbolic link: {name!r}")
    return dest


def specification(args):
    if args.prompt_file:
        return args.prompt_file.read_text(encoding="utf-8").strip()
    if args.prompt:
        return args.prompt.strip()
    if not sys.stdin.isatty():
        return sys.stdin.read().strip()
    print("Paste your feature prompt. Type /end on a separate line to start coding.", flush=True)
    lines = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line == "/end":
            break
        lines.append(line)
    return "\n".join(lines).strip()


def build(args, generate):
    spec = specification(args)
    if not spec:
        raise ValueError("A feature prompt is required.")
    root = Path(git(args.repo, "rev-parse", "--show-toplevel")).resolve()
    head = git(root, "rev-parse", "--verify", "HEAD^{commit}")
    names = git(root, "ls-tree", "-rz", "--name-only", head).split("\0")
    sources = [p for p in names if Path(p).suffix in {".py", ".js", ".ts", ".tsx", ".html", ".css", ".go", ".rs"}]
    context = []
    selected = list(dict.fromkeys([*args.context, *(name for name in sources if name in spec)]))
    for name in selected:
        if name not in names or not name:
            raise ValueError(f"Context file is not in the selected commit: {name}")
        context.append(name + "\n" + git(root, "show", head + ":" + name))
    prompt = ("Feature request:\n" + spec + "\nTracked source paths:\n" + "\n".join(sources[:160])
              + "\nSelected file contents:\n" + "\n".join(context))
    print(f"Qwen is coding against {root} at {head[:12]}...", flush=True)
    answer = generate(prompt)
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", answer.strip(), flags=re.S)
    files = json.loads(fenced.group(1) if fenced else answer.strip())["files"]
    if not isinstance(files, list) or not 1 <= len(files) <= 12:
        raise ValueError("Expected one to twelve generated files.")
    changes = {}
    for item in files:
        name, content = item["path"], item["content"]
        destination(root, name)
        if name in changes or not isinstance(content, str) or "\x00" in content:
            raise ValueError("Invalid or duplicate generated file.")
        if name in names and name not in selected:
            raise ValueError(f"To edit an existing file, run again with --context {name!r}.")
        changes[name] = content
    ident = uuid4().hex[:10]
    worktree = root.parent / (root.name + "-feature-" + ident)
    git(root, "worktree", "add", "--detach", str(worktree), head)
    try:
        for name, content in changes.items():
            path = destination(worktree, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        git(worktree, "--literal-pathspecs", "add", "--", *changes)
    except Exception:
        git(root, "worktree", "remove", "--force", str(worktree))
        raise
    print(f"Generated worktree: {worktree}", flush=True)
    print(git(worktree, "diff", "--cached", "--stat"), flush=True)
    do_check = args.check
    if not do_check and sys.stdin.isatty():
        try:
            do_check = input("Enter /run to check the changes, or Return to finish: ").strip() == "/run"
        except EOFError:
            pass
    if do_check:
        launcher = Path(__file__).resolve().with_name("security-check")
        return subprocess.run([str(launcher), "review", "--repo", str(worktree), "--working-tree"]).returncode
    print(f'To review later: security-check review --repo "{worktree}" --working-tree')
    return 0
