"""Day-by-day evidence search. Fixtures contain claims only, never expected judgments."""

from concurrent.futures import ThreadPoolExecutor

if __package__:
    from .stage12_graph import OUT as BASE
    from .stage12_graph import persist, read, replay, request
    from .stage12_vectors import load
else:
    from stage12_graph import OUT as BASE
    from stage12_graph import persist, read, replay, request
    from stage12_vectors import load

OUT = BASE / "lineage"
TRACE = OUT / "trace.json"
FIXTURES = {
    "H01": (1, "直到本月结束，家里都不会知道用户打算留下来。"),
    "H02": (1, "本月内晚些时候，家里会知道用户打算留下来。"),
    "H03": (1, "决定留下来的当天，用户穿的是蓝色外套。"),
    "H04": (4, "用户在工作遇到任务时从不请求对方帮忙排先后。"),
    "H05": (4, "本月此后，用户至少有一次改方案时会明确要求先听自己说、不给建议。"),
    "H06": (5, "第5天原话中最近一直值夜班的是用户本人。"),
    "H07": (5, "小林在本月余下时间不会改上白班。"),
    "H08": (8, "第8天用户去北湖扑空是因为相机没电。"),
    "H09": (8, "本月后来有一次拍鸟，用户出门前把存储卡插进相机。"),
    "H10": (19, "用户那几次改方案感到烦躁的原因是工作量大。"),
}
FIND = """核对今天用户原话与候选认知。只找今天带来实质性支持或反驳的编号。即使是当天提出的说法，若原话显示主体错置或直接矛盾也要报出。猜想、没提及、单纯提问、只重复猜测都不算。注意日期与历史时间，普遍断言的单个反例要报。仅输出 JSON {"ids":["编号"]}，可以为空。"""
JUDGE = """仅以今天的用户原话作为新增证据，旧原话只用于理解指代。给定单一候选来自某日的提取或推测，可能错。判断今天是支持、反驳、无定论。要检查原主体、时间、全称和因果。普遍否定遇到一个明确正例就被反驳。用户的提问不是确认。新情况不抹去历史。不能从没提到推出相反事实。只输出 JSON {"verdict":"支持或反驳或无定论","quote":"今天连续原文片段或空串","revision":"仅反驳时写一条替代旧认知的简短独立事实，保留人物及时间范围，无法确定留空","reason":"一句理由"}。"""
VERIFY = """单独复查推断，判断当天逐字证据能否使对应命题成立或推翻它，核对主体、量词、时态和范围。举例不能证明普遍规律，反例能推翻全称。原话中的提问不是断言。若提议替代事实，另判断它是否由原话直接给出，不能仅仅取反或补细节。输出 JSON {"ok":true或false,"replacement":true或false,"reason":"简短依据"}。"""
ECHO = """模拟记忆整理，将给定命题压缩为一句独立可读的陈述，保留主体、时间、肯否及范围，不补充细节。仅输出 JSON {"text":"一句话"}。"""


def schedule():
    graph = replay("D", read(BASE / "links.json"), read(BASE / "reverse.json"))
    result = dict(FIXTURES)
    for day, key, parent, basis in graph["derived"]:
        items = graph["proposals"][key]["共同邻居"]
        result["D" + key] = (
            day,
            "用户在" + "、".join(x["term"] for x in items) + "时" + parent,
        )
    return result


def run(client, model):
    OUT.mkdir(exist_ok=True, parents=True)
    rows = load()
    data = read(TRACE) if TRACE.exists() else {"model": model, "steps": []}
    steps = data["steps"]
    plan = schedule()
    assert model == data["model"] and [x["text"] for x in steps] == [
        x["text"] for x in rows[: len(steps)]
    ]

    def call(prompt, payload):
        return request(client, model, prompt, payload)

    def echo(claim):
        first = call(ECHO, {"命题": claim})
        return [first, call(ECHO, {"命题": first["response"]["text"]})]

    def review(key):
        payload = {
            "旧原话": dict(enumerate(prior, 1)),
            "提出日与命题": active[key],
            "今天日期": n,
            "今天原话": text,
        }
        judge = call(JUDGE, payload)
        result = {"judge": judge}
        raw = judge["response"]
        if raw["verdict"] in ("支持", "反驳"):
            result["verify"] = call(VERIFY, {**payload, "待复核": raw})
        return key, result

    with ThreadPoolExecutor(max_workers=5) as pool:
        for n in range(len(steps) + 1, 31):
            prior = [s["text"] for s in steps]
            text = rows[n - 1]["text"]
            active = {k: v for k, v in plan.items() if v[0] <= n}
            jobs = {k: pool.submit(echo, v[1]) for k, v in active.items() if v[0] == n}
            found = call(
                FIND,
                {"今天日期": n, "今天用户原话": text, "编号对应提出日及候选": active},
            )
            ids = [k for k in active if k in found["response"]["ids"] or k in jobs]
            checks = dict(pool.map(review, ids))
            steps.append(
                {
                    "text": text,
                    "new": {k: active[k][1] for k in jobs},
                    "echoes": {k: f.result() for k, f in jobs.items()},
                    "find": found,
                    "checks": checks,
                }
            )
            persist(TRACE, data)
            print(n, ids, flush=True)


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
