"""Exploratory model-generated hypotheses, isolated from the E3 graph."""

import json
from concurrent.futures import ThreadPoolExecutor

if __package__:
    from .stage11_month import OUT, days, request, verdict
else:
    from stage11_month import OUT, days, request, verdict

FILE = OUT / "hypotheses.json"
PROPOSE = """只依据截至今天的原话。先选出今天可能直接验证或推翻的所有待确认假设编号。再视需要提出最多一个由今天线索自然引出的、可用后续原话验证或反驳的简短假设，优先未落实的具体计划、行为规律、未确认的动机。不要重复已知事实、凭空预测、重复已有假设或硬凑。若今天纠正了此前猜测可提出更窄的新假设。假设不是事实。只输出 JSON {"review":[1,2],"hypothesis":"可检验的陈述或空串","cue":"今天逐字的连续原文或空串"}。"""
JUDGE = """逐条核验给出的唯一假设。仅当今天的新增原话结合此前原话实质证实或明确推翻假设时，分别判成立或不成立。未提及、部分符合、条件不同、没有兑现的计划、一例不足以证明普遍规律均判证据不足。不要将问题当事实，不改写假设。仅输出 JSON {"verdict":"成立或不成立或证据不足"}。"""
CITE = """核对拟议结论，只有今天原话直接支持这一改判时摘录今天的逐字连续原文，其他情况返回空串。注意时间、主体、是否仅仅相似、是否真能证实规律。只输出 JSON {"evidence":"逐字片段或空串","reason":"简短说明"}。"""


def selected(raw, pending):
    return list(dict.fromkeys(k for k in raw["review"] if k in pending))


def replay(steps):
    pending = {}
    for n, s in enumerate(steps, 1):
        raw = s["proposal"]["response"]
        if [r["id"] for r in s["reviews"]] != selected(raw, pending):
            raise ValueError("missing review")
        for r in s["reviews"]:
            key = r["id"]
            if key not in pending:
                raise ValueError("unknown hypothesis")
            if verdict(r["judge"]["response"]) != "证据不足":
                fragment = r["cite"]["response"]["evidence"]
                if fragment.strip():
                    if fragment not in s["quote"]:
                        raise ValueError("bad citation")
                    del pending[key]
        if raw["hypothesis"].strip():
            if not raw["cue"].strip() or raw["cue"] not in s["quote"]:
                raise ValueError("bad cue")
            pending[n] = raw["hypothesis"]
    return pending


def run(client, model):
    OUT.mkdir(exist_ok=True, parents=True)
    data = (
        json.loads(FILE.read_text(encoding="utf8"))
        if FILE.exists()
        else {"model": model, "steps": []}
    )
    steps = data["steps"]
    texts = days()
    assert data["model"] == model and [s["quote"] for s in steps] == texts[: len(steps)]

    def review(key):
        payload = {**ctx, "待检验假设": [key, pending[key]]}
        r = {"id": key, "judge": request(client, model, JUDGE, payload)}
        status = verdict(r["judge"]["response"])
        if status != "证据不足":
            r["cite"] = request(client, model, CITE, {**payload, "拟改判": status})
        return r

    with ThreadPoolExecutor(max_workers=4) as pool:
        for n in range(len(steps), len(texts)):
            pending = replay(steps)
            ctx = {"此前原话": dict(enumerate(texts[:n], 1)), "今天": texts[n]}
            proposal = request(client, model, PROPOSE, {**ctx, "待确认": pending})
            reviews = list(pool.map(review, selected(proposal["response"], pending)))
            steps.append({"quote": texts[n], "proposal": proposal, "reviews": reviews})
            print(n + 1, len(replay(steps)), flush=True)
            tmp = FILE.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8"
            )
            tmp.replace(FILE)


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
