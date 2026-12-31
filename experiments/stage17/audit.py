"""Audit the stored graph independently of the writer's subject parser."""

import json
import re
import sys
import zlib
from collections import Counter
from contextlib import closing

from experiments.stage15.audit import ARCHIVE, inspect_edges, replay
from experiments.stage15.probes import SHIFT

from .qa import db17
from .year import HERE, INPUT

RUNS = HERE / "runs.json.zlib"


def save(name, data):
    (HERE / name).write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8"
    )


def extract(db):
    rows = []
    for n, day, text, a, t in db.execute(
        "select n,day,user,answer,trace from runs order by n"
    ):
        assert n == len(rows) + 1 and INPUT[n - 1] == [day, text]
        rows.append([a, json.loads(zlib.decompress(t))])
    return rows


def export():
    with closing(db17()) as db:
        assert db.execute("pragma quick_check").fetchone() == ("ok",)
        rows = extract(db)
        assert len(rows) == 1000
        nodes, data, *_ = replay(rows, False)
        assert nodes == {
            k: json.loads(m) for k, m in db.execute("select id,body from nodes")
        }
        assert data == {
            k: json.loads(m) for k, m in db.execute("select id,body from data")
        }
        RUNS.write_bytes(
            zlib.compress(
                json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode(), 9
            )
        )


def reference():
    # Test labels are kept outside the model input and engine.
    states = {5: ("小林", "夜班"), 18: ("小林", "白班")}
    for n, (_, s) in enumerate(INPUT, 1):
        m = re.fullmatch(SHIFT, s)
        if m:
            states[n] = (m[2], m[3])
    assert len(states) == 24
    return states


def inspect(rows):
    nodes, data, metrics, _ = replay(rows, False)
    edges, bad = inspect_edges(nodes)
    states = reference()
    mismatches = []
    conflicts = []
    for k, m in nodes.items():
        if "refs" in m:
            continue
        utterance = INPUT[m["n"] - 1][1]
        for who, other in [("小林", "小琳"), ("小琳", "小林")]:
            if who in utterance and other not in utterance and other in m["text"]:
                mismatches.append([k, m["n"], utterance, m["text"]])
        if "prev" in m:
            prior = nodes[m["prev"]]["n"]
            if (m["n"] in states or prior in states) and (
                prior not in states
                or m["n"] not in states
                or states[prior][0] != states[m["n"]][0]
            ):
                conflicts.append([m["prev"], k, prior, m["n"]])
    single = []
    leaked = []
    for n, (response, trace) in enumerate(rows, 1):
        user = INPUT[n - 1][1]
        for owner, other in (("小林", "小琳"), ("小琳", "小林")):
            if owner not in user or other in user:
                continue
            single.append(n)
            if other in response:
                leaked.append(
                    {
                        "n": n,
                        "user": user,
                        "reply": response,
                        "decision": trace["calls"][-1]["output"],
                        "checks": trace["delta"].get("guard", []),
                        "saved": trace["delta"]["nodes"],
                        "other_history": [
                            [k, m["text"]]
                            for k, m in trace["context"]["history"].items()
                            if other in m["text"]
                        ],
                    }
                )
    return {
        "single_person_turns": len(single),
        "reply_other_name": leaked,
        "growth": metrics,
        "shift_edges": edges,
        "cross": [x for x in edges if x["cross"]],
        "wrong_shift_names": bad,
        "all_wrong_names": mismatches,
        "other_or_cross": conflicts,
        "ideas": sum("refs" in m and "kind" not in m for m in nodes.values()),
        "cards": [k for k in data if k.startswith("C")],
    }


def bindings(rows):
    states = reference()
    latest = {}
    table = []
    proposals = []
    checks = []
    for n, (answer, trace) in enumerate(rows, 1):
        op = trace["calls"][-1]["output"]
        delta = trace["delta"]
        for d in [delta, trace.get("review", {}).get("delta", {})]:
            checks.extend([n, x] for x in d.get("guard", []))
        added = {
            k: m
            for k, m in delta["nodes"].items()
            if m["n"] == n and m.get("attribute") == "排班"
        }
        if n not in states:
            assert not added
            continue
        who, value = states[n]
        assert len(added) == 1
        k, m = next(iter(added.items()))
        day, user = INPUT[n - 1]
        assert (m["subject"], m["value"], m["period"], m["text"]) == (
            who,
            value,
            day[:7],
            user,
        )
        assert m.get("prev") == latest.get(who)
        assert k in delta["nodes"][f"E{n}"]["refs"]
        if who in latest:
            before = delta["nodes"][latest[who]]
            assert before["next"] == k and before["status"] == "superseded"
        latest[who] = k
        table.append(
            {
                "n": n,
                "id": k,
                "subject": who,
                "state": value,
                "prev": m.get("prev"),
                "text": user,
                "answer": answer,
            }
        )
        proposals.append({"n": n, "decision": op, "checks": delta.get("guard", [])})
    nodes = replay(rows, False)[0]
    live = {
        k
        for k, m in nodes.items()
        if m.get("attribute") == "排班" and m["status"] in ("active", "cold")
    }
    assert live == set(latest.values())
    return {
        "chain": table,
        "latest": latest,
        "proposals": proposals,
        "checks": checks,
        "counts": dict(Counter(x[0] for _, x in checks)),
    }


def report():
    old = json.loads(zlib.decompress(ARCHIVE.read_bytes()))
    rows = json.loads(zlib.decompress(RUNS.read_bytes()))
    assert len(old) == len(rows) == 1000
    result = {"before": inspect(old), "after": inspect(rows), **bindings(rows)}
    save("audit.json", result)
    for label in ("before", "after"):
        part = result[label]
        print(
            label,
            part["growth"][-1],
            len(part["shift_edges"]),
            len(part["cross"]),
            part["all_wrong_names"],
            part["other_or_cross"],
        )
    print(result["counts"], result["latest"])


if __name__ == "__main__":
    if "--export" in sys.argv:
        export()
    report()
