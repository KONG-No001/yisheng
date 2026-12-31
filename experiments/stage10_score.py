"""Score an exported trace. The live replay never imports this evaluator."""

import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from yisheng.identity import CheckedIdentityBook, IdentityBook

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "stage10" / "year"


def target(n, q):
    # The first month is free-form, then the archived generator uses recurring sentences.
    if n in (5, 12, 18, 26):
        return (
            "小林",
            ("本人" if n == 18 else "说话人"),
            {5: "夜班", 18: "白班"}.get(n, ""),
        )
    if n <= 30:
        return None, None, ""
    for regex, role in [
        (r"^(.{2})说", "说话人"),
        (r"^今天和(.+?)一起", "同行"),
        (r"^(.{2})来看我的", "访客"),
        (r"排班表出来了，(.{2})现在上(..班|.班)", "本人"),
    ]:
        m = re.search(regex, q)
        if m:
            return m[1], role, m[2] if role == "本人" else ""
    return None, None, ""


def export(path):
    if not path.exists():
        raise FileNotFoundError(path)
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='mode'"
        ).fetchone() and db.execute("SELECT checked FROM mode").fetchone() == (1,):
            raise ValueError("paired scoring requires the original online policy")
        model, prompt = db.execute("SELECT model,prompt FROM config").fetchone()
        records = [
            {
                "n": n,
                "day": day,
                "q": q,
                "raw": json.loads(raw),
                "events": json.loads(events),
                "usage": json.loads(usage),
                "ms": ms,
            }
            for n, day, q, raw, events, usage, ms in db.execute(
                "SELECT * FROM turns ORDER BY n"
            )
        ]
    finally:
        db.close()
    if len(records) != 1000:
        raise ValueError("incomplete trace")
    OUT.mkdir(parents=True, exist_ok=True)
    save("trace", {"model": model, "prompt": prompt, "turns": records}, pretty=False)


def save(name, obj, pretty=True):
    (OUT / (name + ".json")).write_text(
        json.dumps(obj, ensure_ascii=False, indent=2 if pretty else None) + "\n",
        encoding="utf8",
    )


def evaluate(records):
    source = json.loads((ROOT / "stage8/inputs.json").read_text(encoding="utf8"))
    assert [[r["day"], r["q"]] for r in records] == source[: len(records)]
    live = IdentityBook()
    checked = CheckedIdentityBook()
    results = []
    gold_last = {}
    people = defaultdict(list)
    for r in records:
        n, q, raw = r["n"], r["q"], r["raw"]
        original = live.apply(n, q, raw)
        assert original == r["events"]
        fixed = checked.apply(n, q, raw)
        expected, role, shift = target(n, q)
        previous = gold_last.get(expected)
        if expected:
            gold_last[expected] = n
            people[expected].append(n)
        row = {
            "n": n,
            "expected": expected,
            "role": role,
            "shift": shift,
            "previous": previous,
        }
        for label, events in [("live", original), ("checked", fixed)]:
            named = [e for e in events if "id" in e]
            row[label] = named
            match = next((e for e in named if e["name"] == expected), None)
            if label == "live":
                row["correct_id"] = bool(
                    match
                    and match["accepted_link"]
                    and (not previous or match["previous"] is not None)
                )
                row["correct_role"] = bool(match and match["role"] == role)
                row["raw_shift"] = raw[expected][2] if match else ""
        results.append(row)
    return results, people, live, checked


def stats(rows, key):
    c = Counter()
    for r in rows:
        events = r[key]
        e = next((v for v in events if v["name"] == r["expected"]), None)
        c["tp"] += int(bool(e))
        c["fp"] += len(events) - int(bool(e))
        c["fn"] += int(bool(r["expected"] and not e))
        c["links"] += int(bool(e and r["previous"] and e["previous"] == r["previous"]))
        c["shift"] += int(bool(r["shift"] and e and r["shift"] == e.get("shift")))
        c["wrong_shift"] += sum(
            int(
                bool(
                    v.get("shift")
                    and (v["name"] != r["expected"] or v["shift"] != r["shift"])
                )
            )
            for v in events
        )
    return c


def audit_edges(records):
    # Only offline evaluation touches the old database or pair labels.
    if __package__:
        from .stage10 import replay
    else:
        from stage10 import replay
    from yisheng import SubjectEngine

    db = sqlite3.connect(
        (ROOT / "stage8/year.db").as_uri() + "?immutable=1&mode=ro", uri=True
    )
    try:
        nodes = {k: json.loads(v) for k, v in db.execute("SELECT id,body FROM nodes")}
    finally:
        db.close()
    pairs = json.loads((ROOT / "stage10/pairs.json").read_text(encoding="utf8"))
    by_turn = defaultdict(list)
    for pair in pairs:
        by_turn[pair["turn"]].append(pair)
    original = IdentityBook()
    checked = CheckedIdentityBook()
    comparisons = []
    for row in records:
        n, q = row["n"], row["q"]
        for book in (original, checked):
            book.apply(n, q, row["raw"])
        for pair in by_turn[n]:
            new = nodes[pair["id"]]
            old = nodes[new["prev"]]
            assert new["evidence"] in q
            result = {"id": pair["id"], "turn": n, "label": pair["label"]}
            for field, book in [("online_names", original), ("checked_names", checked)]:
                result[field] = replay(
                    SubjectEngine, old, new, q, names=tuple(book.names.values())
                )
            comparisons.append(result)
    return comparisons


def report():
    trace = json.loads((OUT / "trace.json").read_text(encoding="utf8"))
    records = trace["turns"]
    assert len(records) == 1000
    rows, people, live, checked = evaluate(records)
    save("audit", rows, False)
    expected = sum(len(v) for v in people.values())
    links = expected - len(people)
    shifts = sum(bool(r["shift"]) for r in rows)
    a, b = stats(rows, "live"), stats(rows, "checked")
    lines = [
        "# 第十阶段续 · 从空库认识人",
        "",
        f"使用 {trace['model']}，365 天、1,000 轮按顺序逐条调用。每轮只输入当前日期、用户原话、已经建立的编号和称呼以及前两轮原话。第一轮人物表为空。原始输入来自[第八阶段](../../stage8/inputs.json)，未加载历史回复、姓名表、事件、评分答案或向量。",
        "",
        "## 模型自己做对了多少",
        "",
        f"- 按原话句式及首月单独复核，有 {len(people)} 个具名称呼、{expected} 轮具名人物提及。模型命中 {a['tp']} 轮，漏掉 {a['fn']} 轮。另有 {a['fp']} 次非目标称呼进入在线人物表（按提及计）。",
        f"- 在 {links} 次再次提及中，模型给出正确已有编号 {sum(r['correct_id'] for r in rows if r['previous'])} 次。程序按称呼精确匹配后的链接另算。新人物使用 0，实际编号由程序顺序分配。",
        f"- 人名和角色同时匹配 {sum(r['correct_role'] for r in rows)}/{expected}。角色是本轮身份，例如访客、同行，并非永久标签。排班公告归为本人。",
        f"- 模型正确抽取人物和班次 {sum(r['shift'] == r['raw_shift'] for r in rows if r['shift'])}/{shifts}。",
        f"- {sum(bool([v for v in r['events'] if 'rejected' in v]) for r in records)} 轮包含未通过结构或原文检查的字段，包括无人时模型返回的包装字段。这些字段没有成为人物。",
        "",
        "## 固定模型输出，改变校验",
        "",
        "|指标|在线原版|离线修正|",
        "|---|---:|---:|",
        f"|登记的不同称呼数|{len(live.names)}|{len(checked.names)}|",
        f"|正确人物提及 / {expected}|{a['tp']}|{b['tp']}|",
        f"|错误登记的提及次数|{a['fp']}|{b['fp']}|",
        f"|正确连接至上一次同人提及 / {links}|{a['links']}|{b['links']}|",
        f"|正确保存班次 / {shifts}|{a['shift']}|{b['shift']}|",
        f"|错误保存班次|{a['wrong_shift']}|{b['wrong_shift']}|",
        "",
        "在线原版要求姓名在原文中、结构正确，编号按完整称呼匹配。离线修正过滤代词、组织后缀和缺乏依据的新称呼，按具体班次词校验。原版误把“排班表”和“晚班”算作两个班次。修正规则参考了本次运行，重放不会改变当时模型看到的索引，不能视为第二次在线实验。",
        "",
        "## 人物表的形成",
        "",
        "|在线编号|称呼|首次登记轮|在线提及|参考提及|修正后提及|",
        "|---|---|---:|---:|---:|---:|",
    ]
    for key, name in live.names.items():
        seq = [r["n"] for r in rows if any(x["name"] == name for x in r["live"])]
        second = sum(any(x["name"] == name for x in r["checked"]) for r in rows)
        lines.append(
            f"|{key}|{name}|{seq[0]}|{len(seq)}|{len(people.get(name, []))}|{second}|"
        )
    lines.extend(
        [
            "",
            "## 按月观察积累",
            "",
            "|月份|具名提及|识别正确|模型编号正确 / 重复提及|新增非目标提及|月底索引大小（在线 / 修正）|",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    names_by_mode = {"live": set(), "checked": set()}
    for month in range(1, 13):
        part = [r for r in rows if int(records[r["n"] - 1]["day"][5:7]) == month]
        totals = stats(part, "live")
        for mode, seen in names_by_mode.items():
            seen.update(e["name"] for r in part for e in r[mode])
        repeats = [r for r in part if r["previous"]]
        lines.append(
            f"|{month}|{totals['tp'] + totals['fn']}|{totals['tp']}|{sum(r['correct_id'] for r in repeats)}/{len(repeats)}|{totals['fp']}|{len(names_by_mode['live'])} / {len(names_by_mode['checked'])}|"
        )
    lines.extend(["", "## 误登记何时再次出现", ""])
    for name in live.names.values():
        if name not in people:
            mentions = [
                r["n"] for r in rows if any(e["name"] == name for e in r["live"])
            ]
            lines.append(
                f"- {name}　首次在第 {mentions[0]} 轮，最后在第 {mentions[-1]} 轮，共 {len(mentions)} 次。"
            )
    lines.extend(
        ["", "## 按角色复核", "", "|参考角色|提及|人名和角色均正确|", "|---|---:|---:|"]
    )
    for role in sorted({r["role"] for r in rows if r["role"]}):
        group = [r for r in rows if r["role"] == role]
        lines.append(f"|{role}|{len(group)}|{sum(r['correct_role'] for r in group)}|")
    lines.extend(["", "## 排班时间线（离线修正）", ""])
    for name in sorted({r["expected"] for r in rows if r["shift"]}):
        history = [
            str(r["n"]) + " 轮 " + e["shift"]
            for r in rows
            for e in r["checked"]
            if e["name"] == name and e.get("shift")
        ]
        lines += ["- " + name + "　" + " → ".join(history)]
    lines += ["", "## 从原话核对", ""]
    for i in (10, 18, 36, 39, 122, 129):
        r = records[i - 1]
        lines.extend(
            [
                f"- 第 {i} 轮　{r['q']}　模型返回 `{json.dumps(r['raw'], ensure_ascii=False)}`。"
            ]
        )
    comparisons = audit_edges(records)
    assert len(comparisons) == 80
    save("edges", comparisons)
    lines.extend(
        [
            "",
            "## 把当轮已学到的人物交还给 SubjectEngine",
            "",
            "仅在评分时读取旧库的 80 条替代边。逐轮重建当时的人物索引，包含本轮已识别的人，禁止使用未来名单。固定原先的替代请求，仍由上一轮相同的属性规则判断能否覆盖旧节点。这是离线压力测试，模型没有在本轮重新生成这些替代请求。",
            "",
            "|复核类别|旧请求数|在线名单允许覆盖|修正名单允许覆盖|",
            "|---|---:|---:|---:|",
        ]
    )
    for label in ("跨主体", "同主体同属性", "不确定"):
        subset = [c for c in comparisons if c["label"] == label]
        lines.append(
            f"|{label}|{len(subset)}|{sum(c['online_names']['replaced'] for c in subset)}|{sum(c['checked_names']['replaced'] for c in subset)}|"
        )
    lines.extend(
        [
            "",
            "[逐条替代检查](edges.json)",
            "",
            "## 解释边界",
            "",
            "只测具名人物、当轮角色、身份链接和班次。在线记录每轮先写入 SQLite 再继续。属于独立的身份记忆实验，没有重跑完整 Agent 的回复、归纳或工作任务。可从公开轨迹逐轮恢复原始索引。身份按相同称呼评估，样本没有同名异人、化名和多方对话，首月后模板高度重复。指标不能说明已解决通用指代消解、别名合并或污染传播。",
            "",
            f"成功请求累计输入 {sum(r['usage'][0] for r in records):,} Token，输出 {sum(r['usage'][1] for r in records):,} Token。逐轮调用等待合计 {sum(r['ms'] for r in records) / 1000:.1f} 秒。未计接口探测或失败请求的 Token。",
            "",
            "[年末问答和引用](questions.md) · [原始轨迹](trace.json) · [逐轮对照](audit.json) · [在线脚本](../../stage10_year.py) · [离线评分](../../stage10_score.py)",
        ]
    )
    (OUT / "report.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    print("\n".join(lines[:24]))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--export", type=Path)
    args = parser.parse_args()
    if args.export:
        export(args.export.resolve())
    report()
