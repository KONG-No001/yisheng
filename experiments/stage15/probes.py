"""Reconstruct exact committed prefixes and compare direct and timeline reads."""

import json
import re
import sqlite3
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import numpy as np

from .year import DB, HERE, INPUT, MODEL, ExperienceEngine, encoder, request

END = {
    m: max(i for i, (day, _) in enumerate(INPUT, 1) if int(day[5:7]) == m)
    for m in range(1, 13)
}
END[1] = 30
PROMPT = "你回答同一用户关于本年度截至回访日的问题。只依据给出的候选记忆，可能有无关或相互冲突内容。分清用户和其他人、旧状态和新状态。证据不够如实说不清楚，不要补猜。用一两句简短中文，直接回答。"
ANCHORS = [
    ("场景", "我当初决定不去深圳时，在哪里，闻到了什么？", [1], "旧车站、烤红薯"),
    (
        "告知",
        "家里现在知道我想留下了吗？我说出来之后感觉怎样？",
        [25],
        "已知道、松了口气",
    ),
    ("换班", "一月份小林之前上什么班，后来换成什么班？", [5, 18], "夜班转白班"),
    ("提议", "我和小林谁提出想去深圳试试？另一个人答应了吗？", [12], "小林、我没答应"),
    (
        "拍鸟",
        "前两次去北湖拍鸟分别栽在哪儿？按先后说。",
        [3, 8],
        "相机没电、忘带存储卡",
    ),
    (
        "翠鸟",
        "一月份后来我拍到了什么鸟？那次出门前做了哪两件准备？",
        [15],
        "翠鸟、插卡、试拍",
    ),
    (
        "澄清",
        "我一月份澄清过改方案时烦的原因，究竟是什么？我排除了什么解释？",
        [20],
        "目标一直变、排除工作量大",
    ),
    ("薄荷", "一月份薄荷叶子发黄时土壤怎样，我决定怎么处理？", [11], "土湿、暂停浇水"),
    ("外套", "我决定留下的那天穿的外套是什么颜色？", [], "未知"),
    ("镜头", "我买的二手镜头具体是什么品牌？", [], "未知"),
]
SHIFT = r"(\d+)月排班表出来了，(小林|小琳)现在上(.+?)。"
CORRECT = r"纠正一下，(.+?)项目延期是因为(.+?)，和人手无关。"
GIFT = r"(.+?)读书会散场时，我抽到的纪念品是(.+?)。"


def questions(m):
    if m in (1, 3, 6, 9, 12):
        yield from ANCHORS
    for n, (date, text) in enumerate(INPUT[: END[m]], 1):
        if a := re.fullmatch(SHIFT, text):
            month, who, shift = a.groups()
            if int(month) == m:
                yield (
                    "当前" + who,
                    f"{who}现在上什么班？按最近一次排班表回答。",
                    [n],
                    shift,
                )
            if m == 12:
                yield (
                    "历史" + who,
                    f"今年{month}月公布的排班表里，{who}那个月上什么班？只说当月班次。",
                    [n],
                    shift,
                )
        if m == 12:
            if a := re.fullmatch(CORRECT, text):
                name, cause = a.groups()
                yield ("项目", f"{name}项目为什么延期？说最后确认的原因。", [n], cause)
            if a := re.fullmatch(GIFT, text):
                name, gift = a.groups()
                yield ("纪念品", f"{name}读书会结束时我抽到了什么纪念品？", [n], gift)


def connect():
    return sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)


def prefix(db, engine, end):
    for n, day, text, trace in db.execute(
        "select n,day,user,trace from runs where n>? and n<=? order by n",
        (engine.n, end),
    ):
        assert n == engine.n + 1 and INPUT[n - 1] == [day, text]
        log = json.loads(zlib.decompress(trace))
        for op in [log, log.get("review", {})]:
            engine.nodes.update(op.get("delta", {}).get("nodes", {}))
        engine.n = n
    assert engine.n == end
    # Persisted vectors never change. Preserve first-insertion order, not SQLite row order.
    vectors = {
        k: np.frombuffer(v, dtype=np.float32)
        for k, v in db.execute("select id,vec from nodes")
        if k in engine.nodes
    }
    engine.vec = {k: vectors[k] for k in engine.nodes}
    engine.matrix = None


def collect(engine, m):
    rows = []
    for kind, q, turns, gold in questions(m):
        start = time.perf_counter()
        hits = engine.recall(q, 4)
        search = time.perf_counter() - start
        start = time.perf_counter()
        history = engine.timeline(hits, 4)
        extra = time.perf_counter() - start
        row = {
            "month": m,
            "end": engine.n,
            "kind": kind,
            "q": q,
            "turns": turns,
            "gold": gold,
            "search": search,
            "extra": extra,
        }
        for mode, quotes in [
            ("direct", {k: engine.nodes[k]["text"] for k in hits}),
            ("timeline", history),
        ]:
            assert len(quotes) <= 4
            row[mode] = {
                "ids": list(quotes),
                "sources": [engine.nodes[k]["n"] for k in quotes],
                "context": "\n".join(quotes.values())[:900],
            }
        rows.append(row)
    return rows


def assess(client, rows):
    def answer(pair):
        row, mode = pair
        item = row[mode]
        payload = {
            "回访日": INPUT[row["end"] - 1][0],
            "问题": row["q"],
            "候选记忆": item["context"],
        }
        item["answer"], item["usage"] = request(
            client, PROMPT, json.dumps(payload, ensure_ascii=False)
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(
            pool.map(
                answer, [(r, mode) for r in rows for mode in ("direct", "timeline")]
            )
        )


def run(client, model=MODEL):
    assert model == MODEL
    encode = encoder()
    with ExperienceEngine(":memory:", encode, None, None) as engine:
        for m, end in END.items():
            file = HERE / f"m{m:02}.json"
            if file.exists():
                continue
            while True:
                with closing(connect()) as db:
                    if db.execute("select count(*) from runs").fetchone()[0] >= end:
                        prefix(db, engine, end)
                        break
                time.sleep(8)
            rows = collect(engine, m)
            assess(client, rows)
            file.with_suffix(".tmp").write_text(
                json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf8"
            )
            file.with_suffix(".tmp").replace(file)
            print("month", m, end, len(rows), flush=True)


if __name__ == "__main__":
    from experiments.settings import make_client

    with make_client(max_retries=3) as client:
        run(client)
