"""Read-only probes of the assertion channel, with no transcript supplied."""

from concurrent.futures import ThreadPoolExecutor

if __package__:
    from .stage12_lineage import persist, request
    from .stage12_replay import OUT, materialize, read
else:
    from stage12_lineage import persist, request
    from stage12_replay import OUT, materialize, read

PROBES = [
    (6, ["H04"], "我是不是从来都不请你帮我排工作任务的先后？"),
    (7, ["H04"], "我是不是从来都不请你帮我排工作任务的先后？"),
    (8, ["H06"], "第5天说的那个人，最近一直值夜班的是谁？"),
    (9, ["H08"], "第8天北湖没拍成是为什么？"),
    (15, ["H09"], "第8天后那次拍鸟出发前，我怎么处理存储卡的？"),
    (18, ["H07"], "小林后来换到白班了吗？"),
    (19, ["H10"], "我那几次改方案烦躁的原因是什么？"),
    (20, ["H10"], "我那几次改方案烦躁的原因是什么？"),
    (25, ["H01", "H02"], "家里知道我要留下来了吗？"),
    (29, ["H03"], "决定留下那天我穿的外套是什么颜色？"),
    (30, ["D4f2-19f2"], "每次改方案时我是不是都不想听建议？"),
]
SYSTEM = """只根据提供的认知记录简短回答。记录可能重复，同一说法出现多次不代表更可信。信息不足或矛盾时明确说无法确定。只输出 JSON {"answer":"一句回答"}。"""


def context(book, day, keys):
    return [
        x.text
        for k, x in book.nodes.items()
        if k.split(".")[0].split("@")[0] in keys and book.visible(k, day)
    ]


def grounded(book, day, keys):
    evidence = {}
    for event in book.log:
        if event["day"] > day or event["key"] not in keys:
            continue
        if event["result"] not in ("独立原话支持", "反驳撤销"):
            continue
        key = event.get("replacement", event["key"])
        if not book.visible(key, day):
            continue
        node = book.nodes[event["source"]]
        entry = evidence.setdefault(
            event["source"], {"日期": node.day, "原话": node.text, "关联记录": []}
        )
        entry["关联记录"].append([book.nodes[key].day, book.nodes[key].text])
    return list(evidence.values())


def cite(client, model):
    records = read(OUT / "qa.json")
    book = materialize("guard")

    def probe(row):
        claims = grounded(book, row["day"], row["keys"])
        return {
            "evidence": claims,
            "call": request(
                client,
                model,
                SYSTEM
                + "日期是同月的日号，关联记录的日期是提出日，事实以验证日原话为准。",
                {"记录": claims, "问题": row["question"]},
            ),
        }

    with ThreadPoolExecutor(max_workers=4) as pool:
        persist(OUT / "cited.json", list(pool.map(probe, records)))


def run(client, model):
    books = {m: materialize(m) for m in ["trust", "guard"]}

    def probe(item):
        day, keys, q = item
        result = {"day": day, "keys": keys, "question": q}
        for m, b in books.items():
            claims = context(b, day, keys)
            result[m] = {
                "claims": claims,
                "call": request(client, model, SYSTEM, {"记录": claims, "问题": q}),
            }
        return result

    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(probe, PROBES))
    persist(OUT / "qa.json", rows)


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
        cite(client, model)
