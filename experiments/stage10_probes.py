"""Independent, read-only year-end probes. Never inject reference answers or turns."""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "stage10" / "year"
PROMPT = """当前是2025年12月31日。仅根据提供的班次索引回答，务必核对人物和记录月份，不能从过往状态猜测。只输出 JSON 对象，answer 字段为原词班次或未知，turn 字段为支持回答的整数轮号（缺失时为0）。"""


def timeline(rows, days, key):
    return [
        [r["n"], days[r["n"]], e["name"], e["shift"]]
        for r in rows
        for e in r[key]
        if "shift" in e
    ]


def select(indexes, key, q):
    if key == "scoped":
        return [item for item in indexes["checked"] if item[2] in q]
    return indexes[key]


def run(client, model, *, extend=False):
    trace = json.loads((OUT / "trace.json").read_text(encoding="utf8"))
    assert len(trace["turns"]) == 1000 and model == trace["model"]
    rows = json.loads((OUT / "audit.json").read_text(encoding="utf8"))
    days = {r["n"]: r["day"] for r in trace["turns"]}
    qs = json.loads((ROOT / "stage8/scores.json").read_text(encoding="utf8"))
    questions = [q["q"] for q in qs if "排班表" in q["q"]]
    assert len(questions) == 22
    indexes = {k: timeline(rows, days, k) for k in ("live", "checked")}

    def ask(pair):
        key, q = pair
        payload = {"记录（轮号、日期、称呼、班次）": select(indexes, key, q), "问题": q}
        for attempt in range(3):
            try:
                r = client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": PROMPT},
                        {
                            "role": "user",
                            "content": json.dumps(payload, ensure_ascii=False),
                        },
                    ],
                    temperature=0,
                    response_format={"type": "json_object"},
                    extra_body={"thinking": {"type": "disabled"}},
                    max_tokens=120,
                )
                reply = json.loads(r.choices[0].message.content)
                return {
                    "index": key,
                    "q": q,
                    "reply": reply,
                    "usage": [r.usage.prompt_tokens, r.usage.completion_tokens],
                }
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(attempt + 1)

    groups = ["live", "checked", "scoped"]
    previous = []
    if extend:
        saved = json.loads((OUT / "probes.json").read_text(encoding="utf8"))
        assert (
            saved["indexes"] == indexes
            and model == saved["model"]
            and PROMPT == saved["prompt"]
        )
        previous = [r for r in saved["results"] if r["index"] != "scoped"]
        groups = ["scoped"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        records = previous + list(
            pool.map(ask, [(key, q) for q in questions for key in groups])
        )
    data = {"model": model, "prompt": PROMPT, "indexes": indexes, "results": records}
    (OUT / "probes.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    score(data, qs)


def score(data, qs):
    gold = {item["q"]: item for item in qs}
    lines = [
        "# 年末只读问答 · 排班归属",
        "",
        "每组独立回答相同的 22 道题，只给该组实际存下的班次记录，前两组混合所有人的完整时间线。第三组是在发现漏答后追加的对照，只按题目中出现的完整称呼筛选，不筛月份。没有给参考答案、目标轮号或聊天原文。要求同时给出答案和来源轮号。三组输入均来自同一次年度运行，修正组为离线重新校验。",
        "",
        "|索引|记录数|班次正确|班次和出处都对|未知|",
        "|---|---:|---:|---:|---:|",
    ]
    for key, label in (
        ("live", "在线原版"),
        ("checked", "离线修正"),
        ("scoped", "修正后按人筛选"),
    ):
        group = [r for r in data["results"] if r["index"] == key]
        assert len(group) == 22 and len({r["q"] for r in group}) == 22
        correct = [r for r in group if r["reply"].get("answer") == gold[r["q"]]["gold"]]
        cited = [
            r
            for r in correct
            if str(r["reply"].get("turn")) == str(gold[r["q"]]["turn"])
            and any(
                t[0] == gold[r["q"]]["turn"]
                for t in select(data["indexes"], key, r["q"])
            )
        ]
        counts = sorted({len(select(data["indexes"], key, r["q"])) for r in group})
        size = " 或 ".join(map(str, counts))
        unknown = sum(r["reply"].get("answer") == "未知" for r in group)
        lines.append(f"|{label}|{size}|{len(correct)}/22|{len(cited)}/22|{unknown}|")
    lines += [
        "",
        "|问题|参考班次和轮号|在线原版|离线修正|按人筛选|",
        "|---|---|---|---|---|",
    ]
    for q, item in gold.items():
        if "排班表" not in q:
            continue
        values = []
        for key in ("live", "checked", "scoped"):
            r = next(
                x["reply"] for x in data["results"] if x["index"] == key and x["q"] == q
            )
            values.append(f"{r.get('answer')} ({r.get('turn')})")
        lines.append(
            f"|{q}|{item['gold']} ({item['turn']})|{values[0]}|{values[1]}|{values[2]}|"
        )
    lines += [
        "",
        f"66 次独立提问累计输入 {sum(x['usage'][0] for x in data['results'])} Token，输出 {sum(x['usage'][1] for x in data['results'])} Token。三组读取同一组开发题，不能与第八阶段的开放检索直接比较。",
        "",
        "[请求索引和原始回答](probes.json) · [年度报告](report.md)",
    ]
    (OUT / "questions.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    print("\n".join(lines[:9]))


if __name__ == "__main__":
    from settings import make_client, model

    run(make_client(), model)
