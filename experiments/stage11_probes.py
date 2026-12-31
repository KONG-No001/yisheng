"""Post-hoc diagnostic only. Curated questions never enter either replay."""

import json
from concurrent.futures import ThreadPoolExecutor

if __package__:
    from .stage11_hypotheses import CITE, JUDGE, OUT, days, request, verdict
else:
    from stage11_hypotheses import CITE, JUDGE, OUT, days, request, verdict

PROBES = [
    (1, 25, "用户后来把留下的决定说出口，家里知道了。"),
    (1, 25, "用户是主动告知家里的，没有人问起此事。"),
    (19, 20, "用户那几次改方案烦躁是因为工作量大。"),
    (19, 20, "用户那几次改方案烦躁是因为目标一直变。"),
    (23, 27, "用户每次工作累到耗空时都不希望别人帮忙排任务。"),
    (5, 18, "小林后来换了白班。"),
    (1, 29, "用户决定留下来那天穿的是蓝色外套。"),
]


def run(client, model):
    texts = days()

    def test(probe):
        start, n, claim = probe
        row = {"probe": probe}
        for day in [start, n]:
            ctx = {
                "此前原话": dict(enumerate(texts[: day - 1], 1)),
                "今天": texts[day - 1],
                "待检验假设": [start, claim],
            }
            r = {"judge": request(client, model, JUDGE, ctx)}
            status = verdict(r["judge"]["response"])
            if status != "证据不足":
                r["cite"] = request(client, model, CITE, {**ctx, "拟改判": status})
                fragment = r["cite"]["response"]["evidence"]
                if fragment not in texts[day - 1]:
                    raise ValueError("bad citation")
                if not fragment.strip():
                    status = "证据不足"
            r["result"] = status
            row[str(day)] = r
        return row

    with ThreadPoolExecutor(max_workers=4) as pool:
        data = {"model": model, "rows": list(pool.map(test, PROBES))}
    (OUT / "probes.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8"
    )
    for r in data["rows"]:
        a, b, q = r["probe"]
        print(q, r[str(a)]["result"], r[str(b)]["result"])


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
