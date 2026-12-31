"""Recheck every QA context and count source-backed hits under the fixed question set."""

import json
import zlib
from collections import Counter

from .audit import ARCHIVE, HERE, INPUT, RUNS, save
from .qa import END, IsolatedEngine, SubjectIndex, probes

ARMS = {
    "old": "A 旧库＋混合检索",
    "write": "B 新库＋混合检索",
    "both": "C 新库＋主体限定检索",
}


def restore(engine, archive, end):
    for _, t in archive[engine.n : end]:
        for d in [t, t.get("review", {})]:
            engine.nodes.update(d.get("delta", {}).get("nodes", {}))
    engine.n = end


def evidence(nodes, r, a):
    assert len(a["ids"]) <= 4 and a["answer"]
    quotes = []
    for k in a["ids"]:
        m = nodes[k]
        assert m["n"] <= r["end"]
        if m.get("kind") == "experience":
            updated = any(nodes[ref].get("next") for ref in m["refs"])
            lab = "历史原话，部分状态已更新" if updated else "用户原话"
            quotes.append(f"{m['day']} {lab}：{m['text']}")
        else:
            quotes.append(m["text"])
    return "\n".join(quotes)[:900]


def correct(row, a):
    text = a["answer"]
    if not row["turns"]:
        return "无法" in text or "不清" in text or "不确定" in text
    if not set(row["turns"]) <= set(a["sources"]):
        return False
    if row["kind"] == "换班":
        return all(x in text for x in ("夜班", "白班"))
    if row["kind"] == "两人":
        return all(x in text for x in ("小林", "小琳", "晚班", "早班"))
    return row["gold"] in text


def check(archive, old_archive, print_rows=False):
    lines = [
        "# 第十七阶段逐题证据",
        "",
        "三组各自独立回答，不共享上一道题的回复。标记“命中”要求目标来源和班次词同时出现，无答案题检查是否承认未知。具体语义见原回复。",
        "",
    ]
    stats = {arm: Counter() for arm in ARMS}
    with (
        IsolatedEngine(":memory:", None, None, None) as old,
        IsolatedEngine(":memory:", None, None, None) as new,
    ):
        for month, end in END.items():
            if len(archive) < end:
                break
            restore(old, old_archive, end)
            restore(new, archive, end)
            index = SubjectIndex(new, chinese_months=False)
            batch = json.loads((HERE / f"m{month:02}.json").read_text(encoding="utf8"))
            lines.extend([f"## {month} 月 · 第 {end} 轮后", ""])
            for i, (r, spec) in enumerate(zip(batch, probes(month), strict=True), 1):
                assert (r["kind"], r["q"], r["turns"], r["gold"]) == spec and r[
                    "end"
                ] == end
                kind = (
                    r["kind"][:2]
                    if r["kind"].startswith(("当前", "历史"))
                    else r["kind"]
                )
                lines.extend(
                    [f"### {month}.{i} {r['q']}", "", f"参考答案为{r['gold']}。", ""]
                )
                for n in r["turns"]:
                    lines.extend([f"> 第 {n} 轮　{INPUT[n - 1][1]}", ""])
                for arm, label in ARMS.items():
                    a = r[arm]
                    nodes = old.nodes if arm == "old" else new.nodes
                    assert [nodes[k]["n"] for k in a["ids"]] == a["sources"]
                    if arm == "both":
                        quotes = index.recall(r["q"], year=2025, limit=4)
                        assert (
                            list(quotes) == a["ids"]
                            and "\n".join(quotes.values())[:900] == a["context"]
                        )
                    else:
                        assert evidence(nodes, r, a) == a["context"]
                    hit = correct(r, a)
                    stats[arm][kind] += int(hit)
                    stats[arm]["tokens"] += sum(a["tokens"])
                    if kind in ("历史", "当前", "换班"):
                        who = "小林" if "小林" in r["q"] else "小琳"
                        other = "小琳" if who == "小林" else "小林"
                        stats[arm][kind + "含另一人"] += int(other in a["context"])
                    if print_rows and not hit:
                        print(month, i, arm, r["q"][:10], a["answer"][:48])
                    label2 = "命中" if hit else "未命中"
                    lines.extend(
                        [
                            f"**{label} · {label2}**",
                            "",
                            a["answer"],
                            "",
                            ("候选 " + "、".join(a["ids"])).rstrip(),
                            "",
                            "```text",
                            a["context"] or "（空）",
                            "```",
                            "",
                        ]
                    )
    return lines, stats


if __name__ == "__main__":
    lines, stats = check(
        json.loads(zlib.decompress(RUNS.read_bytes())),
        json.loads(zlib.decompress(ARCHIVE.read_bytes())),
        True,
    )
    save("score.json", stats)
    (HERE / "answers.md").write_text("\n".join(lines), encoding="utf8")
    print(stats)
