"""Offline checks for the annual replay. No API, grading model or prompt changes."""

import json
import re
import statistics
import sys
import zlib
from collections import Counter
from contextlib import closing

from .probes import (
    END,
    HERE,
    INPUT,
    SHIFT,
    ExperienceEngine,
    connect,
    questions,
)

ARCHIVE = HERE / "runs.json.zlib"
MODES = ("direct", "timeline")


def dump(name, value):
    (HERE / name).write_text(
        json.dumps(value, ensure_ascii=False, indent=2), encoding="utf8"
    )


def export():
    with closing(connect()) as db:
        assert db.execute("pragma quick_check").fetchone() == ("ok",)
        rows = []
        for n, day, user, answer, t in db.execute("select * from runs order by n"):
            assert INPUT[n - 1] == [day, user] and len(rows) + 1 == n
            rows.append([answer, json.loads(zlib.decompress(t))])
        assert len(rows) == len(INPUT) == 1000
        nodes = {k: json.loads(v) for k, v in db.execute("select id,body from nodes")}
        data = {k: json.loads(v) for k, v in db.execute("select id,body from data")}
        assert db.execute("select distinct length(vec) from nodes").fetchall() == [
            (2048,)
        ]
        assert replay(rows)[0:2] == (nodes, data)
        ARCHIVE.write_bytes(
            zlib.compress(
                json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode(), 9
            )
        )


def check_month(n, engine, results):
    month = list(END.values()).index(n) + 1
    batch = json.loads((HERE / f"m{month:02}.json").read_text(encoding="utf8"))
    specs = list(questions(month))
    if month not in (1, 12):
        early = json.loads((HERE / "early.json").read_text(encoding="utf8"))
        batch.extend(r for r in early if r["month"] == month)
        specs.extend(
            s
            for s in questions(12)
            if s[0] == "项目" and int(INPUT[s[2][0] - 1][0][5:7]) == month
        )
    for row, spec in zip(batch, specs, strict=True):
        assert (row["kind"], row["q"], row["turns"], row["gold"]) == spec
        assert row["end"] == n and row["month"] == month
        hits = row["direct"]["ids"]
        quotes = engine.timeline(hits)
        assert list(quotes) == row["timeline"]["ids"]
        for mode in MODES:
            a = row[mode]
            assert len(a["ids"]) <= 4 and a["answer"]
            assert [engine.nodes[k]["n"] for k in a["ids"]] == a["sources"]
            assert all(t <= n for t in a["sources"])
            texts = (
                quotes.values()
                if mode == "timeline"
                else [engine.nodes[k]["text"] for k in hits]
            )
            assert a["context"] == "\n".join(texts)[:900]
        results.append(row)


def replay(rows, check=True):
    metrics = []
    results = []
    data = {}
    stats = Counter()
    with ExperienceEngine(":memory:", None, None, None) as engine:
        nodes = engine.nodes
        for n, (answer, t) in enumerate(rows, 1):
            day, text = INPUT[n - 1]
            assert t["context"]["user"] == text and t["context"]["today"] == day
            assert answer == t["calls"][-1]["output"]["a"]
            for k, node in t["context"]["history"].items():
                assert nodes[k] == node and node["n"] < n
            calls = t["calls"][:]
            if "review" in t:
                calls.append(t["review"])
            for call in calls:
                stats["input"] += call["usage"][0]
                stats["output"] += call["usage"][1]
                stats["calls"] += 1
            stats["ms"] += t["ms"]
            for o in [t, t.get("review", {})]:
                if not o:
                    continue
                delta = o["delta"]
                nodes.update(delta["nodes"])
                data.update(delta["data"])
                stats["rejections"] += len(delta["errors"])
            if n in END.values():
                if check:
                    check_month(n, engine, results)
                exp = [v for v in nodes.values() if v.get("kind") == "experience"]
                metrics.append(
                    dict(
                        end=n,
                        nodes=len(nodes),
                        experiences=len(exp),
                        retired=sum(m["status"] == "invalid" for m in exp),
                        **stats,
                    )
                )
        for k, m in nodes.items():
            if m.get("kind") == "experience":
                assert k == "E" + str(m["n"]) and m["text"] == INPUT[m["n"] - 1][1]
                assert all(nodes[r]["n"] == m["n"] for r in m["refs"])
            if "next" in m:
                assert nodes[m["next"]]["prev"] == k
        return nodes, data, metrics, results


def inspect_edges(nodes):
    links = []
    for k, m in nodes.items():
        if "next" not in m:
            continue
        new = nodes[m["next"]]
        left = INPUT[m["n"] - 1][1]
        right = INPUT[new["n"] - 1][1]
        a, b = re.fullmatch(SHIFT, left), re.fullmatch(SHIFT, right)
        if a and b:
            links.append(
                {
                    "old": k,
                    "new": m["next"],
                    "before": m["n"],
                    "after": new["n"],
                    "from_text": left,
                    "to_text": right,
                    "cross": a[2] != b[2],
                }
            )
    shifts = []
    for n, (_, text) in enumerate(INPUT, 1):
        match = re.fullmatch(SHIFT, text)
        if match:
            other = "小林" if match[2] == "小琳" else "小琳"
            for k, m in nodes.items():
                if m["n"] == n and "refs" not in m and other in m["text"]:
                    shifts.append([n, k, text, m["text"], m["status"]])
    return links, shifts


def main():
    if "--export" in sys.argv:
        export()
    rows = json.loads(zlib.decompress(ARCHIVE.read_bytes()))
    assert len(rows) == 1000 and len({d for d, _ in INPUT}) == 365
    nodes, data, metrics, results = replay(rows)
    assert len(results) == 126
    links, wrong = inspect_edges(nodes)
    summary = {
        "growth": metrics,
        "node_status": dict(
            Counter(
                ("experience" if "kind" in m else "idea" if "refs" in m else "fact")
                + "."
                + m["status"]
                for m in nodes.values()
            )
        ),
        "rejected_ops": dict(
            Counter(
                str(e[0])
                for _, t in rows
                for op in [t, t.get("review", {})]
                for e in op.get("delta", {}).get("errors", [])
            )
        ),
        "tool_turns": [
            {
                "n": n,
                "tools": [
                    call["output"]["tool"]
                    for call in t["calls"]
                    if "tool" in call["output"]
                ],
                "saved": list(t["delta"]["data"]),
            }
            for n, (_, t) in enumerate(rows, 1)
            if "摘录卡" in INPUT[n - 1][1]
        ],
        "rumors": [
            {
                "n": n,
                "nodes": {
                    k: [m["status"], m.get("next")]
                    for k, m in nodes.items()
                    if m["n"] == n and "refs" not in m
                },
            }
            for n, (_, text) in enumerate(INPUT, 1)
            if "我听说是人手不够" in text
        ],
        "shifts": links,
        "mismatched_names": wrong,
        "archived": [
            k
            for k, m in nodes.items()
            if m.get("kind") == "experience" and m["status"] == "invalid"
        ],
        "missing": [n for n in range(1, 1001) if f"E{n}" not in nodes],
        "cards": [k for k in data if k.startswith("C")],
        "response_tokens": {
            mode: sum(sum(r[mode]["usage"]) for r in results) for mode in MODES
        },
        "latency_ms": {
            k: round(statistics.median(r[k] for r in results if k in r) * 1000, 3)
            for k in ("search", "extra")
        },
    }
    dump("audit.json", summary)
    print(
        metrics[-1],
        len(links),
        sum(r["cross"] for r in links),
        len(wrong),
        summary["response_tokens"],
        summary["latency_ms"],
    )


if __name__ == "__main__":
    main()
