"""Offline, no answer model. A query gives the date and setting, withholding smell and outcome."""

import re
from collections import Counter
from contextlib import closing

from .audit import dump
from .probes import INPUT, ExperienceEngine, connect, encoder, prefix


def cases():
    for n, (day, text) in enumerate(INPUT, 1):
        match = re.fullmatch("(.+?)路过(.+?)，闻到(.+?)的味道，(.+?)。", text)
        if match:
            when, where, smell, what = match.groups()
            yield {
                "turn": n,
                "date": day,
                "cue": when + "路过" + where,
                "q": f"{int(day[5:7])}月{int(day[8:])}日{when}路过{where}，闻到了什么？还发生了什么？",
                "smell": smell,
                "what": what,
            }


def main():
    rows = list(cases())
    assert len(rows) == 230 and len({r["date"] for r in rows}) == len(rows)
    cache = dict(
        zip([r["q"] for r in rows], encoder()([r["q"] for r in rows]), strict=True)
    )
    with (
        closing(connect()) as db,
        ExperienceEngine(
            ":memory:", lambda qs: [cache[q] for q in qs], None, None
        ) as engine,
    ):
        prefix(db, engine, 1000)
        for row in rows:
            n = row["turn"]
            row["stored"] = f"E{n}" in engine.nodes
            row["same_cue"] = sum(x["cue"] == row["cue"] for x in rows)
            hits = engine.recall(row["q"], 4)
            for mode, ids in [
                ("direct", hits),
                ("timeline", list(engine.timeline(hits))),
            ]:
                src = [engine.nodes[k]["n"] for k in ids]
                row[mode] = {
                    "ids": ids,
                    "sources": src,
                    "episode": f"E{n}" in ids,
                    "wrong_scenes": [
                        j
                        for j in src
                        if j != n
                        and "路过" in INPUT[j - 1][1]
                        and "闻到" in INPUT[j - 1][1]
                    ],
                }
    dump("scenes.json", rows)
    print(Counter(r["stored"] for r in rows))
    for mode in ["direct", "timeline"]:
        print(
            mode,
            sum(r[mode]["episode"] for r in rows),
            sum(r["turn"] in r[mode]["sources"] for r in rows),
        )


if __name__ == "__main__":
    main()
