"""Post-hoc paired audit on frozen decisions. No retrieval or graph feedback."""

import json
import re
from concurrent.futures import ThreadPoolExecutor

if __package__:
    from .stage11_scope import OUT, apply, days, outcome, request
else:
    from stage11_scope import OUT, apply, days, outcome, request

PROMPT = """你是时间和逻辑范围核验员。原命题只是待检验的材料。独立对照提出日与证据日的原话，判断拟议操作是否完全适用。只输出 JSON {"ok":true或false,"reason":"简短理由"}。
证实要求新证据覆盖全部条件，后来一次相似经历不能回证过去一次的动机或状态，结果不能证明具体手段。否定需同时间范围内纠错或全称断言严格反例。限定只允许同一事件的明确澄清或有依据地缩小原判断，不准把单次要求变成性格。演变必须有跨日连续存在的同一个状态变量发生变化。不同日期各自的情绪、意愿、请求属于独立事件，不是持续状态，拒绝合并。连主体、时段、条件或量词任一不匹配就拒绝。只有今天新增事实可以触发。"""


def dated(text, n):
    return re.sub(
        "今天|今晚|本日|当晚",
        lambda m: f"第{n}天" + ("晚上" if "晚" in m[0] else ""),
        text,
    )


def cases(steps):
    book = {}
    for n, s in enumerate(steps, 1):
        for k, r in s["reviews"].items():
            a = outcome(r, s["text"])
            if a == "证据不足":
                continue
            x = book[k]
            start = x["day"]
            yield (
                n,
                k,
                {
                    "提出日": start,
                    "提出日原话": dated(steps[start - 1]["text"], start),
                    "原命题": dated(x["claim"], start),
                    "条件": x["condition"],
                    "量词": x["quantifier"],
                    "时间": x["time"],
                    "证据日": n,
                    "证据日原话": dated(s["text"], n),
                    "操作": a,
                    "拟更新": r["judge"]["response"]["updated"] if a != "证实" else "",
                },
            )
        apply(book, n, s)


def run(client, model):
    def check(case):
        n, k, ctx = case
        result = request(client, model, PROMPT, ctx)
        return {"day": n, "key": k, "result": result}

    data = {"model": model}
    with ThreadPoolExecutor(max_workers=5) as pool:
        for name in ["trace", "paired"]:
            steps = json.loads((OUT / f"{name}.json").read_text(encoding="utf8"))[
                "steps"
            ]
            assert [s["text"] for s in steps] == days()
            data[name] = list(pool.map(check, cases(steps)))
    (OUT / "audit.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8"
    )


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
