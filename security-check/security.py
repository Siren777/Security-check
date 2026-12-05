"""Static SQL review and a local, supervised detector for the demo."""

import ast
from collections import Counter

BASELINE = {"binop": True}


def _sql_calls(source):
    calls = []
    for node in ast.walk(ast.parse(source)):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in {"execute", "executemany", "executescript"} and node.args):
            calls.append(node)
    return calls


def static_review(source):
    """Flag nonliteral SQL passed directly to common execution methods."""
    return [
        (node.lineno, "Review dynamically constructed SQL. Bind values separately.")
        for node in _sql_calls(source)
        if not (isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str))
    ]


def feature(source):
    query, = _sql_calls(source)
    return type(query.args[0]).__name__.lower()


def train(cases):
    votes = Counter()
    for source, has_issue in cases:
        votes[feature(source)] += 1 if has_issue else -1
    return {**BASELINE, **{key: score > 0 for key, score in votes.items() if score}}


def score(model, source):
    return model.get(feature(source), False)


def evaluate(cases, current, candidate, training_sources):
    if len(cases) != 40 or sum(row["issue"] for row in cases) != 20:
        raise ValueError("Expected 20 issue cases and 20 clean cases")
    sources = {row["source"] for row in cases}
    if len(sources) != 40 or sources.intersection(training_sources):
        raise ValueError("Evaluation cases must be distinct and held out")

    results = []
    failures = 0
    for case in cases:
        try:
            old = score(current, case["source"])
            new = score(candidate, case["source"])
        except (SyntaxError, ValueError, TypeError):
            failures += 1
            continue
        results.append((case["issue"], old, new))
    old_hits = sum(issue and old for issue, old, new in results)
    new_hits = sum(issue and new for issue, old, new in results)
    regressions = sum(issue and old and not new for issue, old, new in results)
    new_false_positives = sum(not issue and not old and new for issue, old, new in results)
    return {
        "current_detections": old_hits,
        "candidate_detections": new_hits,
        "current_false_positives": sum(not issue and old for issue, old, new in results),
        "candidate_false_positives": sum(not issue and new for issue, old, new in results),
        "regressions": regressions,
        "new_false_positives": new_false_positives,
        "failures": failures,
        "adopt": new_hits >= old_hits + 2 and not (regressions or new_false_positives or failures),
    }
