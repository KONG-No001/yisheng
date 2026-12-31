"""Separate daily searches for support and refutation; reuse prior identical calls."""

from concurrent.futures import ThreadPoolExecutor

if __package__:
    from .stage12_lineage import JUDGE, OUT, TRACE, VERIFY, persist, read, request
else:
    from stage12_lineage import JUDGE, OUT, TRACE, VERIFY, persist, read, request

SEARCH = """对照今天原话逐条找出可能受到【方向】的全部命题编号。只查这个方向。即使一个陈述能影响多条命题也全部列出。留意时间范围，前一次行为不能否定下一次预测。禁止把没提及当作否定。候选可以宽松，后续另有审查。仅输出 JSON {"ids":[]}。"""


def run(client, model):
    data = read(TRACE)
    jobs = []
    active = {}
    prior = []
    for n, s in enumerate(data["steps"], 1):
        active.update({k: [n, v] for k, v in s["new"].items()})
        jobs.append((n, s, dict(active), list(prior)))
        prior.append(s["text"])

    def day(job):
        n, s, claims, history = job
        text = s["text"]
        ctx = {"今天日期": n, "今天原话": text, "命题及提出日": claims}
        searches = [
            request(client, model, SEARCH.replace("【方向】", d), ctx)
            for d in ("支持", "反驳")
        ]
        extra = {}
        for k, v in claims.items():
            if k in s["checks"] or not any(k in a["response"]["ids"] for a in searches):
                continue
            payload = {
                "旧原话": dict(enumerate(history, 1)),
                "提出日与命题": v,
                "今天日期": n,
                "今天原话": text,
            }
            judge = request(client, model, JUDGE, payload)
            extra[k] = {"judge": judge}
            raw = judge["response"]
            if raw["verdict"] in ("支持", "反驳"):
                extra[k]["verify"] = request(
                    client, model, VERIFY, {**payload, "待复核": raw}
                )
        return {"day": n, "searches": searches, "extra": extra}

    with ThreadPoolExecutor(max_workers=5) as pool:
        result = list(pool.map(day, jobs))
    persist(OUT / "dual.json", result)
    print([(s["day"], list(s["extra"])) for s in result if s["extra"]])


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
