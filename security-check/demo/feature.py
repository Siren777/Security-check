"""Check a feature patch against a pinned local main commit in a disposable Git index."""
import ast
import os
import subprocess
import tempfile
from pathlib import Path

from flask import jsonify, request


def git(directory, *args, data=None, env=None):
    return subprocess.run(["git", "-C", str(directory), *args], input=data,
                          capture_output=True, timeout=30, env=env, check=True).stdout


def inspect_patch(repo, patch, review_findings):
    if not repo.is_absolute() or not repo.is_dir():
        raise ValueError("Enter the absolute path to the target Git repository.")
    root = Path(os.fsdecode(git(repo, "rev-parse", "--show-toplevel").rstrip()))
    if repo.resolve() != root.resolve():
        raise ValueError("Choose the repository root. A parent repository was detected.")
    main = git(root, "rev-parse", "--verify", "refs/heads/main^{commit}").decode().strip()
    objects = os.fsdecode(git(root, "rev-parse", "--path-format=absolute", "--git-path", "objects").rstrip())
    stages = [dict(name="Spec", status="Complete", detail=f"Local main at {main}.")]
    findings = []
    checked = []
    with tempfile.TemporaryDirectory() as temp:
        git(temp, "init", "--bare", "--quiet")
        env = {**os.environ, "GIT_ALTERNATE_OBJECT_DIRECTORIES": objects,
               "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        git(temp, "read-tree", main, env=env)
        try:
            git(temp, "apply", "--cached", "--3way", "--whitespace=nowarn", "-", data=patch, env=env)
            if git(temp, "ls-files", "--unmerged", env=env):
                raise ValueError("Unresolved merge conflicts.")
        except (subprocess.CalledProcessError, ValueError):
            stages.append(dict(name="Build", status="On hold", detail="Patch conflicts with main or cannot be applied."))
            stages.extend(dict(name=name, status="Not run", detail="Resolve the patch and upload again.")
                          for name in ("Test", "Security", "Ship"))
            return dict(stages=stages, findings=[], draft=None, reply="Merge check blocked this feature.")
        paths = git(temp, "diff", "--cached", "--name-only", "-z", main, env=env).split(b"\0")
        paths = [os.fsdecode(path) for path in paths if path]
        if not paths:
            raise ValueError("The patch introduces no changes on main.")
        stages.append(dict(name="Build", status="Passed", detail=f"Clean merge preview across {len(paths)} changed files."))
        for path in paths:
            if not path.endswith(".py"):
                continue
            entry = git(temp, "ls-files", "--stage", "--", ":(literal)" + path, env=env)
            if not entry.startswith((b"100644 ", b"100755 ")):
                continue
            oid = entry.split(b" ", 2)[1].decode()
            if int(git(temp, "cat-file", "-s", oid, env=env)) > 512_000:
                raise ValueError("A changed Python file exceeds the 512 KB review limit.")
            source = git(temp, "cat-file", "blob", oid, env=env)
            try:
                tree = ast.parse(source)
                findings.extend((line, f"{path}: {message}") for line, message in review_findings(tree, source))
            except (SyntaxError, ValueError, RecursionError) as error:
                stages.extend([dict(name="Test", status="Failed", detail=f"{path}: {error}"),
                               dict(name="Security", status="Not run", detail="Syntax check incomplete."),
                               dict(name="Ship", status="On hold", detail="Fix syntax before shipping.")])
                return dict(stages=stages, findings=[], draft=None, reply="The syntax check failed.")
            checked.append(path)
    stages.extend([dict(name="Test", status="Syntax passed" if checked else "Not run",
                        detail=f"Checked {len(checked)} Python files. Project tests were not run."),
                   dict(name="Security", status=("Needs review" if findings else "No findings") if checked else "Not run",
                        detail=f"{len(findings)} static findings. Rules cover changed Python files."),
                   dict(name="Ship", status="Awaiting review", detail="Recheck main before merging.")])
    report = [f"# Feature review\n\nTarget main: {main}", "## Changed files", *paths,
              "## Verification", *(stage["detail"] for stage in stages[1:]),
              *(f"Line {line}: {message}" for line, message in findings)]
    return dict(stages=stages, findings=findings, draft="\n".join(report),
                reply=f"The patch applies cleanly to local main at {main[:12]}. Review the checks below.")


def upload(review_findings):
    if request.headers.get("X-Feature-Review") != "1":
        return jsonify(error="Submit the patch through the review form."), 403
    file = request.files.get("patch")
    if not file or not file.filename.lower().endswith((".patch", ".diff")):
        return jsonify(error="Upload a Git .patch or .diff file."), 400
    try:
        return jsonify(inspect_patch(Path(request.form.get("repo", "")).expanduser(), file.read(), review_findings))
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        message = str(error) if isinstance(error, ValueError) else "Could not read the repository or its local main branch."
        return jsonify(error=message), 400
