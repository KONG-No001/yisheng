"""Stage 12. Shared extraction, one isolated day or prefix per request."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if __package__:
    from .stage11_formal_blind import days, prefix, request
else:
    from stage11_formal_blind import days, prefix, request

OUT = Path(__file__).resolve().parent / "stage12"
PROMPT = """把给定的当日发言转为可比较的简短语义谓词。只输出 JSON {"atoms":[["主体","C或R","谓词短语","+或-","连续原文"]]}。最多7项，允许空列表。主体为用户或明确的被转述人，禁止混淆。C=明确经历、处境、状态、活动或感受，每个具体概念单列。R=对话中直接表达的交互意愿，用概括动作短语，不写时间人称；想被听见、希望解决问题等按表达的实际意思独立列出。回顾性问题本身不作为偏好。否定时使用正向谓词加 -，肯定用 +。不要将假设、计划当已发生事件，不要猜未说的原因、需求或性格。每行必须是5个非空字符串，引文逐字来自当日发言。格式例 {"atoms":[["用户","C","散步","+","出去走走"],["用户","R","陪伴","-","不用陪我"]]}，禁止照抄示例。"""


def valid(obj, text):
    if not isinstance(obj, dict) or not isinstance(obj.get("atoms"), list):
        return False
    return all(
        isinstance(x, list)
        and len(x) == 5
        and all(isinstance(t, str) and t.strip() and not t.startswith("?") for t in x)
        and x[1] in ("C", "R")
        and x[3] in ("+", "-")
        and x[4] in text
        for x in obj["atoms"]
    )


def run(client, model):
    OUT.mkdir(exist_ok=True, parents=True)
    path = OUT / "days.json"
    data = (
        json.loads(path.read_text(encoding="utf8"))
        if path.exists()
        else {"model": model, "steps": []}
    )
    rows = data["steps"]
    texts = days()
    assert model == data["model"] and [s["text"] for s in rows] == texts[: len(rows)]

    def extract(text):
        calls = []
        for i in range(4):
            r = request(
                client,
                model,
                PROMPT,
                {"发言": text, "格式提醒": "每项五列，严格核对原文" if i else ""},
            )
            calls.append(r)
            if valid(r["response"], text):
                return calls
        raise ValueError(text)

    with ThreadPoolExecutor(max_workers=4) as pool:
        for i in range(len(rows), len(texts), 2):
            block = texts[i : i + 2]
            jobs = [[pool.submit(extract, x) for x in (prefix(t), t)] for t in block]
            for t, (p, f) in zip(block, jobs, strict=True):
                rows.append({"text": t, "prefix": p.result(), "full": f.result()})
                tmp = path.with_suffix(".tmp")
                tmp.write_text(
                    json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8"
                )
                tmp.replace(path)
                print(len(rows), flush=True)


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
