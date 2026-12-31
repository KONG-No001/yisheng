"""Audit only. Test the full claim on each source in isolation."""

if __package__:
    from .stage12_graph import OUT, persist, read, replay, request
else:
    from stage12_graph import OUT, persist, read, replay, request

CHECK = """只给出某一天原话，逐项判断它是否足以支持候选概念中的全部含义，不能借用别的日期，不能把语义相近但不同的要求互相代替。只输出 JSON {"full":true或false,"supported":"原话明确支持的核心内容或空串","reason":"简短理由"}。"""


def run(client, model):
    g = replay("D", read(OUT / "links.json"), read(OUT / "reverse.json"))
    results = {}
    for _, key, parent, _ in g["derived"]:
        results[key] = [
            request(client, model, CHECK, {"原话": node["text"], "候选": parent})
            for node in g["proposals"][key]["待比较"]
        ]
    persist(OUT / "audit.json", results)
    print(results)


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
