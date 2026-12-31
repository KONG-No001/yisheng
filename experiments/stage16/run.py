"""Replay the Stage 15 frozen year. No new writes, answers or model grading."""

import json
import re
import time
import zlib
from contextlib import closing
from pathlib import Path

import numpy as np

from experiments.stage15.audit import ARCHIVE, replay
from experiments.stage15.probes import (
    ExperienceEngine,
    connect,
    encoder,
    prefix,
    questions,
)
from experiments.stage15.scenes import cases
from experiments.stage15.year import DB
from yisheng.hybrid import HybridIndex

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / "stage15"
CACHE = HERE.parents[1] / "local" / "queries16.npz"
ARMS = {
    "semantic": "S",
    "keyword": "K",
    "graph": "G",
    "time": "T",
    "text": "SK",
    "no_time": "SKG",
    "loose": "SKGT",
    "date_sem": "ST",
    "date_keyword": "KT",
    "no_graph": "SKT",
    "hybrid": "SKGT",
}


def variants(q):
    return {
        "day": q,
        "month": re.sub(r"\d+日", "", q, count=1),
        "undated": q.split("日", 1)[1],
    }


def vectors():
    qs = list(
        dict.fromkeys(
            [q for r in cases() for q in variants(r["q"]).values()]
            + [q for _, q, *_ in questions(12)]
        )
    )
    if not CACHE.exists():
        CACHE.parent.mkdir(exist_ok=True)
        encode = encoder()
        annual = {q for _, q, *_ in questions(12)}
        vec = dict(zip(qs, encode(qs), strict=True))
        for q in annual:
            vec[q] = encode([q])[0]
        np.savez(CACHE, q=qs, x=np.stack(list(vec.values())))
    with np.load(CACHE) as a:
        assert set(a["q"].tolist()) == set(qs)
        cache = dict(zip(a["q"].tolist(), a["x"], strict=True))
    return lambda queries: np.array([cache[q] for q in queries])


def load(engine):
    archived = replay(json.loads(zlib.decompress(ARCHIVE.read_bytes())), False)[0]
    if DB.exists():
        with closing(connect()) as db:
            prefix(db, engine, 1000)
            assert archived == engine.nodes
    else:
        engine.nodes = archived
        engine.n = 1000
        matrix = encoder()([m["text"] for m in archived.values()])
        engine.vec = dict(zip(archived, matrix, strict=True))


def compare(engine, index, q, mode):
    paths = index.paths(q, 2025, history=False)
    dated = index.paths(q, 2025) if paths["scope"] else paths
    start = time.perf_counter()
    best = list(engine.timeline(index.rank(dated)))
    ms = round(1000 * (time.perf_counter() - start), 3)
    hits = {"current_only": list(engine.timeline(index.rank(paths))), "hybrid": best}
    for name, arms in ARMS.items():
        if name == "hybrid" or (mode == "undated" and "T" in arms):
            continue
        keys = index.rank(dated if "T" in arms else paths, arms, strict=name != "loose")
        hits[name] = list(engine.timeline(keys))
    return {
        "q": q,
        "scope": paths["scope"],
        "scope_size": len(dated["T"]),
        "fusion_timeline_ms": ms,
        "hits": hits,
    }


def main():
    saved = json.loads((PREV / "scenes.json").read_text(encoding="utf8"))
    annual = json.loads((PREV / "m12.json").read_text(encoding="utf8"))
    with ExperienceEngine(":memory:", vectors(), None, None) as engine:
        load(engine)
        index = HybridIndex(engine)
        result = []
        for r, old in zip(cases(), saved, strict=True):
            assert all(old[k] == v for k, v in r.items())
            runs = {
                mode: compare(engine, index, q, mode)
                for mode, q in variants(r["q"]).items()
            }
            assert runs["day"]["hits"]["semantic"] == old["timeline"]["ids"]
            result.append({"turn": r["turn"], **runs})
        check = []
        for r in annual:
            trial = compare(engine, index, r["q"], "other")
            assert trial["hits"]["semantic"] == r["timeline"]["ids"]
            check.append(dict(kind=r["kind"], turns=r["turns"], **trial))
        for name, rows in [("scenes", result), ("annual", check)]:
            (HERE / (name + ".json")).write_text(
                json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf8"
            )


if __name__ == "__main__":
    main()
