"""Offline retrieval-only replay. No network requests and no writes to the original DB."""

import argparse
import json
import sqlite3
import tempfile
import zlib
from pathlib import Path
from statistics import mean

from yisheng import WindowedEngine
from yisheng.engine import js

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "stage8"


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def replay(net):
    rows = []
    data = net.data
    net.data = {}
    for n, day, q, blob in net.db.execute(
        "SELECT n,day,user,trace FROM runs ORDER BY n"
    ):
        t = json.loads(zlib.decompress(blob))
        old = t["context"]["work"]
        new = net.working(day, q)
        assert len(new) <= 4 and all(k in net.data for k in new)
        tools = [
            c["output"].get("arg")
            for c in t["calls"]
            if c["output"].get("tool") == "card"
        ]
        rows.append(
            {
                "n": n,
                "day": day,
                "old": len(js(old)),
                "new": len(js(new)),
                "tasks": list(new),
                "card": tools,
            }
        )
        net.data.update(t["delta"]["data"])
    assert net.data == data and len(rows) == 1000
    net.data = data
    return rows


def evaluate(net):
    qs = load(SOURCE / "scores.json")
    results = []
    for i, item in enumerate(qs):
        baseline = load(SOURCE / f"probes/{i:02}.json")["context"]["history"]
        candidates = net.context("2025-12-31", item["q"])["history"]

        def hit(history, item=item):
            return any(
                x["n"] == item["turn"] and item["gold"] in x.get("evidence", "")
                for x in history.values()
            )

        results.append(
            {
                "question": item["q"],
                "expected_turn": item["turn"],
                "expected": item["gold"],
                "before": hit(baseline),
                "after": hit(candidates),
                "first_before": hit(dict(list(baseline.items())[:1])),
                "first_after": hit(dict(list(candidates.items())[:1])),
                "candidates": list(candidates),
            }
        )
    return results


def run(path):
    import torch
    from sentence_transformers import SentenceTransformer

    torch.set_num_threads(3)
    encoder = SentenceTransformer(str(path), device="cpu", local_files_only=True)
    with tempfile.TemporaryDirectory() as td:
        dbpath = Path(td) / "copy.db"
        source = sqlite3.connect(
            (SOURCE / "year.db").as_uri() + "?mode=ro&immutable=1", uri=True
        )
        dest = sqlite3.connect(dbpath)
        source.backup(dest)
        source.close()
        dest.close()

        def encode(texts):
            return encoder.encode(
                texts, normalize_embeddings=True, show_progress_bar=False
            )

        with WindowedEngine(dbpath, encode, None, None) as net:
            net.db.execute("PRAGMA query_only=ON")
            # Batch caching changes computation order only; selection sees past task records.
            texts = [q for (q,) in net.db.execute("SELECT user FROM runs ORDER BY n")]
            tasks = []
            for (blob,) in net.db.execute("SELECT trace FROM runs"):
                d = json.loads(zlib.decompress(blob))["delta"]["data"]
                tasks.extend(
                    str(t["goal"]) + " " + str(t["todo"])
                    for k, t in d.items()
                    if k.startswith("T")
                )
            strings = list(dict.fromkeys(texts + tasks))
            cache = dict(zip(strings, encode(strings)))
            net.encode = lambda batch: (
                [cache[x] for x in batch]
                if all(x in cache for x in batch)
                else encode(batch)
            )
            rows = replay(net)
            net.encode = encode
            scores = evaluate(net)
            first = net.context("2025-12-31", "你还记得我第一次和你说了什么吗？")[
                "first_message"
            ]
            assert first["quote"] == texts[0]
    out = ROOT / "stage9"
    out.mkdir(exist_ok=True)
    for name, value in (("work", rows), ("queries", scores)):
        (out / (name + ".json")).write_text(js(value), encoding="utf8")
    lines = [
        "# 第九阶段 · 固定历史的离线检索对照",
        "",
        "使用第八阶段的 SQLite 快照和 BGE-small-zh-v1.5。每次先用当时已写入的任务构建工作区，再应用该轮增量。两组任务内容完全一致，保留原始记录。新版工作区以同一观察的成功制卡回执识别已完成任务。统计 JSON 字符数，不代表 Token 或 API 费用。",
        "",
        "|月份|轮数|原工作区平均字符|新工作区平均字符|",
        "|---|---:|---:|---:|",
    ]
    for m in range(1, 14):
        r = [x for x in rows if m == 13 or int(x["day"][5:7]) == m]
        label = "全年" if m == 13 else str(m)
        lines.append(
            f"|{label}|{len(r)}|{mean(x['old'] for x in r):.1f}|{mean(x['new'] for x in r):.1f}|"
        )
    lines += ["", "## 历史任务是否仍可见", ""]
    for x in rows:
        if x["card"] or "暂停的那张" in texts[x["n"] - 1]:
            lines.append(
                f"- 第 {x['n']} 轮，原制卡调用 {x['card']}，新工作区包含 {x['tasks']}。"
            )
    lines += [
        "",
        "## 答案证据进入首次上下文的次数",
        "",
        "用年末快照重新检索同样的 44 道问题。两组都只检查首次历史候选，要求事件轮号正确且其原话片段包含目标词。没有将参考答案提供给检索器，未执行模型追加搜索或回答。",
        "",
        "|题型|原版|新版|",
        "|---|---:|---:|",
    ]
    for name, term in [
        ("排班", "排班表"),
        ("纪念品", "纪念品"),
        ("项目", "项目"),
        ("全部", ""),
    ]:
        group = [r for r in scores if term in r["question"]]
        lines.append(
            f"|{name}|{sum(r['before'] for r in group)}/{len(group)}|{sum(r['after'] for r in group)}/{len(group)}|"
        )
    lines += [
        "",
        f"只看排在第一位的证据，原版 {sum(r['first_before'] for r in scores)}/44，新版 {sum(r['first_after'] for r in scores)}/44。",
        "",
        "这是开发集上的复测。初版按月过滤后仍追踪同月更新，命中 42/44。第 36 和 208 轮的小林晚班被错误地连到小琳早班。调整为按记录月直接检索原话后，再次使用了相同题目。原始错误边仍在，当前状态查询仍可能受影响。",
        "",
        "首次发言通过时间索引单独核对，逐字匹配。",
        "",
        "> " + first["quote"],
        "",
        "本次仅验证可见性，不能用来替代原先的 33/44 回答成绩。月份是事件记录月，不自动推断跨月生效日期。保留任务的数量上限不能修复已经串记的主体，也不能自动判断所有任务的结束时间。",
        "",
        "[逐轮工作区](work.json) · [逐题候选](queries.json)",
    ]
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    print("\n".join(lines))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, default=ROOT / ".bge-small-zh")
    run(parser.parse_args().model)
