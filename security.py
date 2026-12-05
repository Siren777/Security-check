"""Security check: rule-based scanner usable as (1) the Security-stage agent
and (2) a baseline 'adapter' for the evaluation gate in learning.py.

Replace or extend RULES (or swap scan_code for your repo's logic) without
touching the rest of the pipeline.
"""
from __future__ import annotations
import re
from dataclasses import dataclass
from .models import Context, Finding, Stage, StageResult


@dataclass(frozen=True)
class Rule:
    id: str
    pattern: re.Pattern
    message: str


def _r(id: str, pat: str, msg: str) -> Rule:
    return Rule(id, re.compile(pat, re.I), msg)


RULES: tuple[Rule, ...] = (
    _r("code-exec", r"\b(eval|exec)\s*\(", "eval/exec on dynamic input"),
    _r("shell-injection", r"subprocess\.\w+\(.*shell\s*=\s*True|os\.system\s*\(", "shell command execution"),
    _r("unsafe-deserialize", r"pickle\.loads?\s*\(|yaml\.load\s*\((?!.*SafeLoader)", "unsafe deserialization"),
    _r("sql-injection",
       r"\.execute\w*\(\s*(f[\"']|[\"'][^\"']*[\"']\s*(\+|%)|.*\.format\()", "SQL built from strings"),
    _r("hardcoded-secret",
       r"(password|passwd|secret|api[_-]?key|token)\s*=\s*[\"'][^\"']{6,}[\"']|AKIA[0-9A-Z]{16}",
       "hardcoded credential"),
    _r("weak-hash", r"hashlib\.(md5|sha1)\s*\(", "weak hash algorithm"),
    _r("tls-verify-off", r"verify\s*=\s*False", "TLS verification disabled"),
    _r("debug-on", r"debug\s*=\s*True", "debug mode enabled"),
    _r("insecure-tempfile", r"tempfile\.mktemp\s*\(", "race-prone temp file"),
)


def scan_code(code: str, path: str = "<code>") -> list[Finding]:
    findings: list[Finding] = []
    for n, line in enumerate(code.splitlines(), 1):
        if line.lstrip().startswith("#"):
            continue
        for rule in RULES:
            if rule.pattern.search(line):
                findings.append(Finding(f"sec:{rule.id}:{path}:{n}", "security",
                                        f"{rule.message}: {line.strip()[:120]}"))
    return findings


def scan_files(files: dict[str, str]) -> list[Finding]:
    return [f for p, c in files.items() for f in scan_code(c, p)]


class SecurityCheckAgent:
    """Registered as the Security stage. Passes only with zero findings."""
    stage = Stage.SECURITY

    def run(self, ctx: Context) -> StageResult:
        found = scan_files(ctx.code)
        return StageResult(Stage.SECURITY, not found, found,
                           f"{len(found)} issue(s)" if found else "clean")


class RuleAdapter:
    """Baseline adapter for the eval gate: flags code if any rule fires."""
    def __init__(self, id: str = "rules-v1"):
        self.id = id

    def detect(self, code: str) -> bool:
        return bool(scan_code(code))
