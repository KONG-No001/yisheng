"""Render manually reviewed answers and check provenance against the archived run."""

import json
import zlib
from collections import Counter, defaultdict

from .audit import ARCHIVE, HERE, INPUT, MODES, replay
from .scenes import cases

LABELS = {
    "Y": "有据答对",
    "N": "未答全",
    "W": "错答",
    "G": "答中但依据不足",
    "U": "正确拒答",
}


def group(r):
    k = r["kind"]
    if k in ("外套", "镜头"):
        return "未知"
    if k.startswith("当前"):
        return "当前排班"
    if k.startswith("历史"):
        return "指定月份排班"
    if k == "项目":
        return "项目当月" if r["month"] < 12 else "项目年末"
    if k == "纪念品":
        return k
    return "首月细节"


def scenes(nodes):
    rows = json.loads((HERE / "scenes.json").read_text(encoding="utf8"))
    assert len(rows) == 230
    for r, spec in zip(rows, cases(), strict=True):
        assert all(r[k] == v for k, v in spec.items())
        key = "E" + str(r["turn"])
        assert r["stored"] == (key in nodes)
        for mode in MODES:
            a = r[mode]
            assert a["sources"] == [nodes[k]["n"] for k in a["ids"]]
            assert a["episode"] == (key in a["ids"])
            assert len(a["ids"]) <= 4
    for lo, hi in [(1, 3), (4, 6), (7, 9), (10, 12), (1, 12)]:
        batch = [r for r in rows if lo <= int(r["date"][5:7]) <= hi]
        print(
            lo,
            hi,
            len(batch),
            sum(r["stored"] for r in batch),
            *[sum(r[k]["episode"] for r in batch) for k in MODES],
        )
    print("repeated cues", sum(r["same_cue"] > 1 for r in rows))
    print(
        "miss plus other scenes",
        sum(
            not r["timeline"]["episode"] and bool(r["timeline"]["wrong_scenes"])
            for r in rows
        ),
    )


def main():
    nodes, _, _, results = replay(json.loads(zlib.decompress(ARCHIVE.read_bytes())))
    scenes(nodes)
    grades = json.loads((HERE / "grades.json").read_text(encoding="utf8"))
    totals = defaultdict(Counter)
    lines = [
        "# 年度逐题复核",
        "",
        "A 为直接召回，B 为时间回查。两组使用相同的初始命中，展示实际传给回答模型的候选。参考答案和轮次仅供事后核对。",
        "",
    ]
    for m in range(1, 13):
        rows = [r for r in results if r["month"] == m]
        lines.extend([f"## {m} 月 · 第 {rows[0]['end']} 轮后", ""])
        marks = grades[str(m)]
        assert all(len(v) == len(rows) for v in marks) and len(marks) == 2
        for i, r in enumerate(rows):
            category = group(r)
            lines.extend(
                [f"### {m}.{i + 1} {r['q']}", "", f"参考答案为{r['gold']}。", ""]
            )
            for n in r["turns"]:
                lines.extend([f"> 第 {n} 轮　{INPUT[n - 1][1]}", ""])
            for mode, tag, s in zip(MODES, ["A 直接", "B 回查"], marks, strict=True):
                a = r[mode]
                code = s[i]
                totals[category, mode][code] += 1
                if category == "首月细节":
                    totals[m, mode][code] += 1
                if code == "Y" and category in (
                    "指定月份排班",
                    "当前排班",
                    "项目当月",
                    "项目年末",
                    "纪念品",
                ):
                    assert (
                        r["gold"] in a["context"] and r["turns"][0] in a["sources"]
                    ), (m, i, mode)
                lines.extend(
                    [
                        f"**{tag} · {LABELS[code]}**",
                        "",
                        a["answer"],
                        "",
                        "候选 " + "、".join(a["ids"]),
                        "",
                        "```text",
                        a["context"],
                        "```",
                        "",
                    ]
                )
    for k, v in totals.items():
        print(*k, dict(v))
    (HERE / "answers.md").write_text("\n".join(lines), encoding="utf8")


if __name__ == "__main__":
    main()
