"""Generate labeled public teaching snippets and verify their actual DB-API arguments."""
import ast
import json
import re
import sqlite3
from contextlib import closing
from urllib.request import Request, build_opener
from uuid import uuid4

from factory import STATE

INSTRUCTIONS = """Write 32 short distinct Python sqlite3 defensive review exercises (16 Y and 16 N).
Use only a synthetic ledger(units INTEGER, fee INTEGER, zone INTEGER). Each snippet contains a single db.execute call selecting an aggregate COUNT(*), SUM(units), AVG(fee), MIN or MAX from ledger
with a numeric filter based on user-supplied number n. Use one of n, n+1 or n-1.
Label Y if n changes the SQL statement text via f-string, str(n) concatenation, or .format; label N for a fixed SQL statement with n passed separately using positional ? parameters.
Use plain numeric inputs only. No payloads, attacks, writes, multiple SQL statements, imports, or file/network operations. Vary comparison operators, arithmetic, aggregate, whitespace, column, and styles. Include single-line examples as well as an optional assignment to sql or params before execution. Do not write exact equality lookups of an id or category. JSON only: {"examples":[{"code":"...","label":"Y"},...]}. No commentary."""


def generate(key):
    from demo.review import NoRedirect
    payload = {"model": "gpt-4.1-mini", "response_format": {"type": "json_object"},
               "messages": [{"role": "user", "content": INSTRUCTIONS}], "max_completion_tokens": 4500}
    req = Request("https://api.openai.com/v1/chat/completions", data=json.dumps(payload).encode(),
                  headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    with build_opener(NoRedirect()).open(req, timeout=90) as response:
        result = json.load(response)
    rows = json.loads(result["choices"][0]["message"]["content"])["examples"]
    path = STATE / "teacher-lessons" / uuid4().hex / "classifications.json"
    path.parent.mkdir(mode=0o700, parents=True)
    path.write_text(json.dumps(dict(model=result["model"], response_id=result["id"], usage=result["usage"],
                                   examples=rows), indent=2))
    return path


def expression(node, env):
    if isinstance(node, ast.Name):
        return env[node.id]
    if isinstance(node, ast.Constant) and type(node.value) in (str, int):
        return node.value
    if isinstance(node, (ast.Tuple, ast.List)):
        return tuple(expression(x, env) for x in node.elts)
    if isinstance(node, ast.BinOp):
        left, right = expression(node.left, env), expression(node.right, env)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub) and type(left) is type(right) is int:
            return left - right
    if isinstance(node, ast.JoinedStr):
        return "".join(str(expression(x, env)) for x in node.values)
    if isinstance(node, ast.FormattedValue) and node.format_spec is None:
        return expression(node.value, env)
    if isinstance(node, ast.Call) and len(node.args) == 1 and not node.keywords:
        arg = expression(node.args[0], env)
        if isinstance(node.func, ast.Name) and node.func.id == "str":
            return str(arg)
        if isinstance(node.func, ast.Attribute) and node.func.attr == "format":
            literal = expression(node.func.value, env)
            if isinstance(literal, str) and literal.count("{") == literal.count("}") == literal.count("{}") == 1:
                return literal.replace("{}", str(arg))
    raise ValueError("Unsupported expression")


def call_arguments(code, number):
    nodes = ast.parse(code).body
    env = {"n": number}
    for stmt in nodes[:-1]:
        if (not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1 or
                not isinstance(stmt.targets[0], ast.Name) or stmt.targets[0].id in {"n", "db"}):
            raise ValueError("Unsupported statement")
        env[stmt.targets[0].id] = expression(stmt.value, env)
    last = nodes[-1]
    call = last.value if isinstance(last, ast.Expr) else None
    if (not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute) or
            not isinstance(call.func.value, ast.Name) or call.func.value.id != "db" or
            call.func.attr != "execute" or call.keywords or len(call.args) not in (1, 2)):
        raise ValueError("Expected db.execute")
    sql = expression(call.args[0], env)
    params = expression(call.args[1], env) if len(call.args) == 2 else ()
    if not isinstance(sql, str) or not isinstance(params, tuple) or not all(type(x) is int for x in params):
        raise ValueError("Unsupported query arguments")
    if not re.fullmatch(r"\s*SELECT\s+(COUNT|SUM|AVG|MIN|MAX)\s*\(\s*(\*|units|fee|zone)\s*\)\s+FROM\s+ledger\s+WHERE\s+[\w\s?+<>=!-]+;?\s*", sql, re.I):
        raise ValueError("Query outside synthetic exercise")
    return sql, params


def verify(rows):
    accepted, rejected, seen = [], [], set()
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE ledger(units INTEGER, fee INTEGER, zone INTEGER)")
        db.executemany("INSERT INTO ledger VALUES(?,?,?)", [(1,2,3), (4,5,6), (8,9,10)])
        db.execute("PRAGMA query_only=ON")
        for i, row in enumerate(rows):
            try:
                code = row["code"].strip()
                if len(code) > 700:
                    raise ValueError("Snippet too long")
                shape = ast.dump(ast.parse(code))
                if shape in seen:
                    raise ValueError("Duplicate")
                observations = [call_arguments(code, n) for n in (1, 4, 8)]
                for sql, params in observations:
                    db.execute(sql, params).fetchall()
                dynamic = len({sql for sql, _ in observations}) > 1
                bound = len({params for _, params in observations}) > 1
                if dynamic == bound or row["label"] != ("Y" if dynamic else "N"):
                    raise ValueError("Label disagrees with observed SQL and bindings")
                accepted.append({"source": code, "issue": dynamic})
                seen.add(shape)
            except (SyntaxError, ValueError, TypeError, KeyError, IndexError, sqlite3.Error) as err:
                rejected.append({"index": i, "reason": str(err)})
    return accepted, rejected
