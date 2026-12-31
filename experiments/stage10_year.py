"""Serial, roster-free person memory experiment. No archive labels at inference time."""

import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROMPT = """逐轮维护人物记忆。输入为之前建立的编号到称呼、前两轮原话和当前用户原话。只抽取当前原话中的具名自然人，不把用户、助手、泛称、地点、项目、植物当人。只有代词且无法可靠指代时不猜。只输出JSON对象，键是当前原话中的人名称呼原文，值是数组[身份编号,角色,班次]。无具名人物返回{}。同一个人复用已知编号；新人物用0，相似名字不等于同人。角色取 说话人、同行、访客、本人、其他 之一。报告其本人排班用本人，转述其说话用说话人，共同办事用同行，来访用访客。班次只填此人当前明确陈述的班次原词（含班字），没有或仅提问填空字符串。不要照抄历史。"""


def compact(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def call(client, model, ctx):
    for attempt in range(5):
        try:
            r = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": PROMPT},
                    {"role": "user", "content": compact(ctx)},
                ],
                response_format={"type": "json_object"},
                temperature=0,
                max_tokens=158,
                extra_body={"thinking": {"type": "disabled"}},
            )
            obj = json.loads(r.choices[0].message.content)
            if not isinstance(obj, dict):
                raise TypeError("object required")
            return obj, [r.usage.prompt_tokens, r.usage.completion_tokens]
        except Exception as exc:
            print(
                "retry",
                type(exc).__name__,
                getattr(exc, "status_code", None),
                flush=True,
            )
            if attempt == 4 or getattr(exc, "status_code", None) in (
                400,
                401,
                402,
                403,
            ):
                raise
            time.sleep(2**attempt)


def run(client, model, path, *, checked=False):
    from yisheng.identity import CheckedIdentityBook, IdentityBook

    inputs = json.loads((ROOT / "stage8/inputs.json").read_text(encoding="utf8"))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS turns(n INTEGER PRIMARY KEY,day TEXT,q TEXT,raw TEXT,events TEXT,usage TEXT,ms INTEGER)"
        )
        db.execute("CREATE TABLE IF NOT EXISTS config(model TEXT,prompt TEXT)")
        settings = db.execute("SELECT * FROM config").fetchall()
        if not settings:
            db.execute("INSERT INTO config VALUES(?,?)", (model, PROMPT))
            db.commit()
        elif settings != [(model, PROMPT)]:
            raise ValueError("different settings")
        db.execute("CREATE TABLE IF NOT EXISTS mode(checked INTEGER NOT NULL)")
        stored = db.execute("SELECT checked FROM mode").fetchone()
        if stored is None:
            if checked and db.execute("SELECT 1 FROM turns LIMIT 1").fetchone():
                raise ValueError("use a fresh database for checked mode")
            db.execute("INSERT INTO mode VALUES (?)", (int(checked),))
            db.commit()
        elif stored[0] != int(checked):
            raise ValueError("different identity policy")
        book = CheckedIdentityBook() if checked else IdentityBook()
        n = 0
        for n, day, q, raw, events in db.execute(
            "SELECT n,day,q,raw,events FROM turns ORDER BY n"
        ):
            if inputs[n - 1] != [day, q] or book.apply(
                n, q, json.loads(raw)
            ) != json.loads(events):
                raise ValueError(f"trace mismatch at turn {n}")
        print("start", n, model, flush=True)
        for i, (day, q) in enumerate(inputs[n:], n + 1):
            ctx = {
                "人物": book.names,
                "前文": inputs[max(0, i - 3) : i - 1],
                "日期": day,
                "当前": q,
            }
            start = time.monotonic()
            raw, usage = call(client, model, ctx)
            events = book.apply(i, q, raw)
            ms = round((time.monotonic() - start) * 1000)
            with db:
                db.execute(
                    "INSERT INTO turns VALUES(?,?,?,?,?,?,?)",
                    (i, day, q, compact(raw), compact(events), compact(usage), ms),
                )
            if i % 50 == 0 or i <= 5:
                print(i, len(book.names), ms, flush=True)


if __name__ == "__main__":
    import argparse

    from settings import make_client, model

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--checked",
        action="store_true",
        help="run a separate live experiment using stronger checks",
    )
    args = parser.parse_args()
    path = (
        ROOT.parent
        / "local"
        / ("identity-checked.db" if args.checked else "identity.db")
    )
    with make_client() as client:
        run(client, model, path, checked=args.checked)
