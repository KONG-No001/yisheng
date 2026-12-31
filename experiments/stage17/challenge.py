"""Reapply archived proposals to their original pre-write graphs, outside the live run."""

import json
import zlib

import numpy as np

from experiments.stage15.audit import ARCHIVE, inspect_edges
from yisheng.isolated import shift_state

from .year import HERE, INPUT, IsolatedEngine


def challenge():
    rows = json.loads(zlib.decompress(ARCHIVE.read_bytes()))
    base = {}
    results = []
    for n, (_, trace) in enumerate(rows, 1):
        day, user = INPUT[n - 1]
        src = shift_state(day, user)
        proposals = trace["calls"][-1]["output"]
        if src:
            with IsolatedEngine(
                ":memory:",
                lambda xs: np.ones((len(xs), 1), dtype=np.float32),
                None,
                None,
            ) as e:
                e.n = n - 1
                e.nodes = {k: dict(m) for k, m in base.items()}
                # Keep old IDs (even duplicates). Annotate the prior facts from their original utterances.
                for k, m in e.nodes.items():
                    if "refs" in m:
                        continue
                    prior = shift_state(*INPUT[m["n"] - 1])
                    if prior:
                        m.update(prior, actor=prior["subject"])
                e.vec = dict.fromkeys(base, np.ones(1, dtype=np.float32))
                visible = set(trace["context"]["history"])
                for name, _, value in trace["context"].get("tools", []):
                    if name == "find":
                        visible.update(value)
                out = e.consolidate(proposals, day, user, visible, {}, {})
                bad = []
                for k, m in out["nodes"].items():
                    if m.get("attribute") != "排班" or m["n"] != n:
                        continue
                    if m["text"] != user or m["subject"] != src["subject"]:
                        bad.append(k)
                    if "prev" in m and e.nodes[m["prev"]]["subject"] != src["subject"]:
                        bad.append(k)
                results.append(
                    {
                        "n": n,
                        "user": user,
                        "proposals": proposals,
                        "checks": out["guard"],
                        "changes": out["nodes"],
                        "bad": bad,
                    }
                )
        for op in (trace, trace.get("review", {})):
            base.update(op.get("delta", {}).get("nodes", {}))
    edges, wrong = inspect_edges(base)
    expected = {(x["after"], x["old"]) for x in edges if x["cross"]}
    blocked = {
        (r["n"], a[1]) for r in results for a in r["checks"] if a[0] == "wrong_target"
    }
    assert expected <= blocked
    assert all(
        any(
            r["n"] == n and ["conflicting_summary", text] in r["checks"]
            for r in results
        )
        for n, _, _, text, _ in wrong
    )
    assert len(results) == 24 and all(not r["bad"] for r in results)
    return results


if __name__ == "__main__":
    result = challenge()
    print([(r["n"], r["checks"]) for r in result if r["checks"]])
    (HERE / "challenge.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8"
    )
