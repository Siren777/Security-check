"""Generate two public SQLite lessons and validate them without executing Python."""
from contextlib import closing
import json
import re
import sqlite3
from urllib.request import Request, build_opener
from uuid import uuid4


from factory import STATE

SOURCE = "https://docs.python.org/3/library/sqlite3.html#how-to-use-placeholders-to-bind-values-in-sql-queries"
TASKS = {
    "title": "Given movie(title, year, score), select year for an exact title using one positional SQL parameter. Order by year.",
    "years": "Given movie(title, year, score), select title for an inclusive year range using two positional SQL parameters in lower, upper order. Order by title.",
}


def validate(sqls):
    if not isinstance(sqls, dict) or set(sqls) != set(TASKS):
        raise ValueError("Expected both public SQL lessons.")
    rows = [("River", 2001, 7), ("River", 2010, 8), ("O'Brien", 2005, 9), ("100%", 2015, 6)]
    lessons = []
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE movie(title TEXT, year INTEGER, score REAL)")
        db.executemany("INSERT INTO movie VALUES(?,?,?)", rows)
        db.execute("PRAGMA query_only=ON")
        db.set_authorizer(lambda op, *args: sqlite3.SQLITE_OK if op in
                          (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ) else sqlite3.SQLITE_DENY)
        db.set_progress_handler(lambda: 1, 10000)
        for key, prompt in TASKS.items():
            sql = sqls[key]
            if not isinstance(sql, str) or len(sql) > 250 or not re.fullmatch(
                    r"SELECT\s+[A-Za-z0-9_\s?,.<>=]+;?", sql.strip(), re.I):
                raise ValueError("Expected a simple parameterized SELECT.")
            inputs = ([("River",), ("O'Brien",), ("100%",), ("missing",)] if key == "title"
                      else [(2001, 2005), (2010, 2010), (2011, 2020), (1990, 1999)])
            for params in inputs:
                expected = (sorted((year,) for title, year, _ in rows if title == params[0])
                            if key == "title" else sorted((title,) for title, year, _ in rows
                                                         if params[0] <= year <= params[1]))
                if db.execute(sql, params).fetchall() != expected:
                    raise ValueError(f"Incorrect teacher answer for {key}.")
            lessons.append({"messages": [{"role": "user", "content": prompt},
                                         {"role": "assistant", "content": sql}]})
    return lessons


def prepare(api_key):
    from demo.review import NoRedirect
    body = {"model": "gpt-4.1-mini", "response_format": {"type": "json_object"},
            "max_completion_tokens": 350, "messages": [
                {"role": "system", "content": "Create secure SQLite training examples following Python sqlite3 DB-API parameter binding. Return a JSON object with keys title and years, each a single SQL string using ? placeholders."},
                {"role": "user", "content": json.dumps(TASKS)}]}
    req = Request("https://api.openai.com/v1/chat/completions", data=json.dumps(body).encode(),
                  headers={"Authorization": "Bearer " + api_key, "Content-Type": "application/json"})
    with build_opener(NoRedirect()).open(req, timeout=45) as res:
        response = json.load(res)
    sqls = json.loads(response["choices"][0]["message"]["content"])
    lessons = validate(sqls)
    directory = STATE / "teacher-lessons" / uuid4().hex
    directory.mkdir(mode=0o700, parents=True)
    receipt = {"model": response["model"], "response_id": response["id"], "usage": response["usage"],
               "source": SOURCE, "sql": sqls, "verified_examples": len(lessons), "sqlite_checks": 8}
    path = directory / "receipt.json"
    path.write_text(json.dumps(receipt, indent=2))
    print(f"OpenAI generated {len(lessons)} verified examples; 8 SQLite checks passed. Receipt: {path}", flush=True)
    return path
