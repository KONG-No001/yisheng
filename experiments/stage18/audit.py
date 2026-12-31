"""Rebuild a conservative read-only sleep overlay from archived decisions."""

import hashlib
from collections import Counter
from itertools import combinations

from .sleep import (
    DAY,
    HERE,
    IDEAS,
    NIGHTS,
    NODES,
    ROWS,
    RUNS,
    SOURCE,
    evidence,
    judged,
    packets,
    read,
    save,
)


def missing_speaker(m):
    name = m.get("actor")
    return bool(
        name
        and m["status"] in ("active", "cold")
        and SOURCE[m["n"]].startswith(name + "说")
        and m["text"].startswith("用户说")
        and name not in m["text"]
    )


def build():
    nights = [read(HERE / f"night{i}.json") for i in range(1, NIGHTS + 1)]
    claims = nights[-1]["snapshot"]
    accepted = {k: x for k, x in claims.items() if x["state"] == "accepted"}
    checks = [read(HERE / f"check{i}.json") for i in (1, 2)]
    votes = {k: [] for k in [*accepted, *IDEAS]}
    for check in checks:
        assert Counter(k for c in check for k in c["ids"]) == Counter(votes.keys())
        for c in check:
            for k, v in c["out"].items():
                grade = v if isinstance(v, str) else v[0]
                assert grade in ("通过", "驳回", "不足")
                votes[k].append(grade)
    old = judged(nights[0]["review"])

    def label(k):
        a, b = votes[k]
        return a if a == b else "分歧"

    pairs = {
        tuple(sorted((m["n"], NODES[m["next"]]["n"])))
        for m in NODES.values()
        if "next" in m
    }
    pairs.update(pair for _, refs in IDEAS.values() for pair in combinations(refs, 2))
    people = {m["actor"] for m in NODES.values() if m.get("actor")}
    overlay = {
        "archive_sha256": hashlib.sha256(RUNS.read_bytes()).hexdigest(),
        "links": {},
        "hypotheses": {},
        "summary_reads": {},
        "reply_warnings": {},
        "hide_ideas": [],
        "quarantine": [],
    }
    details = [
        "# 第十八阶段逐项核验",
        "",
        "票序为初审、正序盲审、逆序盲审。轮号指原对话。纠错对象 A 为旧回复，M 为记忆节点。",
        "",
    ]
    for k, x in {
        **accepted,
        **{k: {"kind": "old", "refs": r, "text": t} for k, (t, r) in IDEAS.items()},
    }.items():
        kind = x["kind"]
        first = old[k][0] if kind == "old" else x["verdict"][0]
        result = "隔离"
        if kind == "old":
            result = "保留原状"
            if first == label(k) == "驳回":
                overlay["hide_ideas"].append(k)
                result = "读取时隐藏"
            elif label(k) != "通过":
                result = "待核对，原库不动"
        elif label(k) == "通过":
            entry = {"refs": x["refs"], "text": x["text"]}
            if kind == "link":
                entry["new_pair"] = tuple(x["refs"]) not in pairs
                result = "新轮对" if entry["new_pair"] else "已有轮对"
                overlay["links"][k] = entry
            if kind == "idea":
                overlay["hypotheses"][k] = entry
                result = "保留为假设"
            if kind == "fix":
                t = x["target"]
                n = x["refs"][0]
                if t.startswith("M") and missing_speaker(NODES[t]):
                    overlay["summary_reads"][t] = {
                        "claim": k,
                        "turn": n,
                        "read_as": SOURCE[n],
                    }
                    result = "按原话读取"
                if t.startswith("A") and any(
                    SOURCE[n].startswith(a + "说")
                    and any(b != a and ROWS[n - 1][0].startswith(b) for b in people)
                    for a in people
                ):
                    overlay["reply_warnings"][t] = {
                        "claim": k,
                        "turn": n,
                        "source": SOURCE[n],
                    }
                    result = "旧回复人名冲突提示"
        if result == "隔离":
            overlay["quarantine"].append(k)
        details.extend(
            [f"## {k} · {result} · {' / '.join([first, *votes[k]])}", "", x["text"], ""]
        )
        if kind == "fix":
            details.extend(
                [f"目标 {x['target']} 原记录 {evidence(x, claims)['原记录']}", ""]
            )
        details.extend(f"- 第 {n} 轮 {DAY[n]}　{SOURCE[n]}" for n in x["refs"])
        details.append("")
    calls = []
    table = [
        "|轮次|去重挡下|格式或引用等未过|送审|初审通过|双通过|双驳回|分歧|累计初审通过|",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for i, night in enumerate(nights, 1):
        drafts = read(HERE / f"draft{i}.json")
        assert len(drafts) == len(packets()) == 13
        calls += drafts + night["review"]
        filtered = Counter(f[2] for f in night["filtered"])
        new = [k for k, x in claims.items() if x["night"] == i]
        yes = [k for k in new if k in accepted]
        counts = Counter(label(k) for k in yes)
        table.append(
            f"|{i}|{filtered['duplicate']}|{filtered['invalid']}|{len(new)}|{len(yes)}|{counts['通过']}|{counts['驳回']}|{counts['分歧']}|{sum(x['state'] == 'accepted' for x in night['snapshot'].values())}|"
        )
    calls += checks[0] + checks[1]
    stats = {
        "rounds": table,
        "usage": [sum(c["usage"][j] for c in calls) for j in (0, 1)],
        "calls": len(calls),
        "missing": sum(x["verdict"][1] == "缺少有效裁决" for x in claims.values()),
        "states": Counter(x["state"] for x in claims.values()),
        "grades": {
            kind: Counter(label(k) for k, x in accepted.items() if x["kind"] == kind)
            for kind in ("link", "idea", "fix")
        },
        "new_pairs": sum(e["new_pair"] for e in overlay["links"].values()),
        "speaker_candidates": sum(map(missing_speaker, NODES.values())),
    }
    return overlay, stats, "\n".join(details)


if __name__ == "__main__":
    overlay, stats, details = build()
    save(HERE / "overlay.json", overlay)
    save(HERE / "stats.json", stats)
    (HERE / "details.md").write_text(details, encoding="utf8")
    print(*stats.pop("rounds"), sep="\n")
    print(stats, overlay["summary_reads"].keys(), overlay["reply_warnings"].keys())


def read_view(overlay):
    """Keep trace IDs and status. Never load inferred links or ideas as facts."""
    if overlay["archive_sha256"] != hashlib.sha256(RUNS.read_bytes()).hexdigest():
        raise ValueError("archive mismatch")
    view = {k: dict(m) for k, m in NODES.items() if k not in overlay["hide_ideas"]}
    for k, patch in overlay["summary_reads"].items():
        if not missing_speaker(view[k]) or view[k]["n"] != patch["turn"]:
            raise ValueError("invalid speaker patch")
        view[k]["text"] = SOURCE[patch["turn"]]
    return view
