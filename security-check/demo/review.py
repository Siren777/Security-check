"""Local review UI and opt-in general advice from an external teacher."""

import ast
import hashlib
import json
import re
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import UUID

from flask import Blueprint, abort, jsonify, render_template, request

from factory import STATE
from security import static_review

review = Blueprint("review", __name__)
ARTIFACTS = ("feature.diff", "tests.txt", "security.json", "learning.json", "PR.md")
TEACHER_QUESTIONS = {
    "sql": "Explain parameterized SQLite queries and escaping LIKE wildcards in Python.",
    "tests": "Suggest defensive regression tests for visibility rules and keyword search.",
}


def verified_bundle(directory):
    manifest = json.loads((directory / "manifest.json").read_bytes())
    if set(manifest) != set(ARTIFACTS):
        raise ValueError("Unexpected manifest")
    files = {}
    for name in ARTIFACTS:
        data = (directory / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != manifest[name]:
            raise ValueError("Bundle changed")
        files[name] = data.decode("utf-8")
    return files


@review.get("/")
def workspace():
    runs = []
    for directory in sorted((STATE / "runs").glob("*"), key=lambda path: path.stat().st_mtime,
                            reverse=True):
        try:
            if str(UUID(directory.name)) != directory.name:
                continue
            bundle = verified_bundle(directory)
        except (OSError, ValueError, TypeError):
            continue
        runs.append((directory.name, json.loads(bundle["learning.json"])))
    selected = request.args.get("run", runs[0][0] if runs else "")
    if selected and selected not in {run_id for run_id, _ in runs}:
        abort(404)
    files = verified_bundle(STATE / "runs" / selected) if selected else None
    learning = json.loads(files["learning.json"]) if files else None
    adoption = next((result for _, result in runs if result["adopt"]), None)
    security = json.loads(files["security.json"]) if files else None
    return render_template("review.html", runs=runs, selected=selected, files=files,
                           security=security, learning=learning, adoption=adoption)


def review_findings(syntax, source):
    findings = [(line, "Review the dynamic SQL and bind values using placeholders.")
                for line, _ in static_review(source)]
    for node in ast.walk(syntax):
        if not isinstance(node, ast.Call):
            continue
        target = node.func
        if isinstance(target, ast.Name) and target.id in {"eval", "exec"}:
            findings.append((node.lineno, "Review the dynamic code execution and handle input as data."))
        if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
            if target.value.id == "pickle" and target.attr in {"load", "loads"}:
                findings.append((node.lineno, "Use a data format that cannot execute code when deserializing untrusted input."))
            if target.value.id == "subprocess" and any(
                    argument.arg == "shell" and isinstance(argument.value, ast.Constant)
                    and argument.value.value is True for argument in node.keywords):
                findings.append((node.lineno, "Pass arguments as a list and call the program without a shell."))
    return sorted(findings)


@review.post("/api/feature")
def review_feature():
    from demo.feature import upload
    return upload(review_findings)


@review.post("/api/review")
def review_code():
    payload = request.get_json(silent=True)
    source = payload.get("code") if isinstance(payload, dict) else None
    if not isinstance(source, str) or not source.strip() or len(source) > 30_000:
        return jsonify(error="Enter between 1 and 30,000 characters of Python code."), 400
    stages = [
        dict(name="Spec", status="Complete", detail="Static review is ready for the submitted Python code."),
        dict(name="Build", status="Received", detail=f"Received {len(source.splitlines())} lines of proposed code."),
    ]
    try:
        syntax = ast.parse(source)
        findings = review_findings(syntax, source)
    except (SyntaxError, ValueError, RecursionError) as error:
        stages.extend([
            dict(name="Test", status="Failed", detail=f"Syntax error on line {getattr(error, 'lineno', None) or 'unknown'}."),
            dict(name="Security", status="Not run", detail="Fix the syntax to resume the review."),
            dict(name="Ship", status="On hold", detail="The syntax check did not pass."),
        ])
        return jsonify(reply="The syntax check failed. Fix the error and submit the code again.",
                       stages=stages, findings=[], draft=None)

    stages.extend([
        dict(name="Test", status="Syntax passed", detail="The syntax check passed. Regression tests were not run."),
        dict(name="Security", status="Needs review" if findings else "No findings",
             detail=f"Static analysis findings: {len(findings)}."),
        dict(name="Ship", status="Awaiting review", detail="Pull request draft created. Merge is on hold."),
    ])
    lines = ["# Security review for proposed feature", "", "## Verification results", "",
             "- Python syntax check passed", "- Regression tests not run", "- Approval pending"]
    lines.extend(f"- Line {line}: {message}" for line, message in findings)
    lines.extend(["", "## Before merging", "", "- Run feature and access control regression tests."])
    reply = ("Review the findings below and submit the revised code when ready."
             if findings else "The static rules returned no findings. Run feature and access control regression tests before merging.")
    return jsonify(reply=reply, stages=stages, findings=findings, draft="\n".join(lines))


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@review.post("/api/teacher")
def teacher():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        abort(400)
    key, topic = payload.get("key"), payload.get("topic")
    if (not isinstance(key, str) or not re.fullmatch(r"sk-[a-zA-Z0-9_-]{12,512}", key)
            or not isinstance(topic, str) or topic not in TEACHER_QUESTIONS):
        return jsonify(error="Check the OpenAI API key and selected question."), 400
    try:
        return jsonify(reply=ask_teacher(key, topic))
    except ValueError as error:
        return jsonify(error=str(error)), 502


def ask_teacher(key, topic):
    # Outbound content is selected exclusively from constants. Code and chat text stay local.
    body = json.dumps({"model": "gpt-4.1-mini", "messages": [
        {"role": "system", "content": "Give brief defensive code-review advice in English."},
        {"role": "user", "content": TEACHER_QUESTIONS[topic]},
    ], "max_completion_tokens": 350}).encode("utf-8")
    outbound = Request("https://api.openai.com/v1/chat/completions", data=body,
                       headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with build_opener(NoRedirect()).open(outbound, timeout=15) as response:
            result = json.loads(response.read(64_000))
        answer = result["choices"][0]["message"]["content"]
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("Missing response")
    except (URLError, TimeoutError, ValueError, KeyError, TypeError, IndexError):
        raise ValueError("Could not connect to OpenAI. Check the API key and model access.") from None
    return answer
