"""Remove previous votes and paraphrases before a fresh entailment check."""

from concurrent.futures import ThreadPoolExecutor

if __package__:
    from .stage12_lineage import OUT, TRACE, persist, read, request
else:
    from stage12_lineage import OUT, TRACE, persist, read, request

RULE = """仅阅读给定的一条用户原话。不要用外部事实，不猜已有结论。拆分命题的必要条件，核对时间和主体。支持要求证据直接蕴含所有必要部分，反驳要求有直接冲突，其他均为未知。“不冲突”绝非“已证实”。部分重合、同一话题、提问不能当支持。全称可被单个反例推翻，未来至少一次的预测不能被较早的一次未发生推翻。返回 JSON {"test":"支持或反驳或未知","reason":"逐项核对的简短理由"}。"""


def run(client, model):
    tasks = {}
    claims = {}
    for n, (s, x) in enumerate(
        zip(read(TRACE)["steps"], read(OUT / "dual.json"), strict=True), 1
    ):
        claims.update({k: [n, c] for k, c in s["new"].items()})
        for k, r in {**s["checks"], **x["extra"]}.items():
            if r.get("verify", {}).get("response", {}).get("ok") is True:
                tasks[f"{n}/{k}"] = {
                    "提出日和命题": claims[k],
                    "今天日期": n,
                    "唯一原话": s["text"],
                }
    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs = {
            k: pool.submit(request, client, model, RULE, v) for k, v in tasks.items()
        }
        results = {k: f.result() for k, f in jobs.items()}
    persist(OUT / "isolated.json", results)
    print([(k, x["response"]["test"]) for k, x in results.items()])


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
