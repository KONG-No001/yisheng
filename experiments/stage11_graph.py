"""Independent graph construction. Only the archived user utterances enter the writer."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from yisheng.cognition_graph import CognitiveGraph

if __package__:
    from .stage11_run import DIALOGUES, ask
else:
    from stage11_run import DIALOGUES, ask

OUT = Path(__file__).resolve().parent / "stage11" / "network"
SYSTEM = """维护可以并存的多条认知。原话是证据，旧认知不是证据。只处理本轮变化，不抄旧图。一个节点只表达一个可以单独纠正的命题，明确主体、条件、时态、来源和不确定性。把一次需求与有条件的偏好分开，情境不同可以并存。不把提问、传闻、假设或玩笑当成确定事实。无关内容可跳过。
只输出JSON {"nodes":[["C序号","独立可读的认知","本轮原话中连续逐字短片段"]],"edges":[["新编号","关系","历史编号"]]}。节点从传入的下个编号开始顺序递增，编号形如C1。每条边必须从本轮新节点指向一个过去轮次的节点。支持=印证旧判断；反驳=相反证据仍存在争议；补充=增加有关信息而非更改；限定=指出旧命题的适用条件或缩小范围；撤销=明确纠错或作废，仅旧命题失效。注意指明所有受影响的节点。撤销不会自动恢复更早的说法，重新确认需新建节点。不要撤销无关事实，条件不同勿误判为冲突。按证据选择关系，无必要不连边。无变化返回{}。"""


def write_case(client, model, case):
    book = CognitiveGraph()
    steps = []
    for quote in DIALOGUES[case]:
        ctx = {
            "原话": book.quotes(),
            "旧图": book.compact(),
            "下个编号": "C" + str(len(book.at()["nodes"]) + 1),
            "本轮原话": quote,
        }
        attempts = []
        for _ in range(3):
            raw, usage = ask(client, model, SYSTEM, ctx)
            attempts.append({"raw": raw, "usage": usage})
            try:
                book.append(quote, raw)
                break
            except (TypeError, ValueError) as err:
                attempts[-1]["error"] = str(err)
                ctx["上次输出及校验错误"] = [raw, str(err)]
        else:
            raw = {}
            book.append(quote, raw)
        steps.append({"quote": quote, "decision": raw, "attempts": attempts})
    (OUT / (case + ".json")).write_text(
        json.dumps({"steps": steps, "graph": book.at()}, ensure_ascii=False, indent=2),
        encoding="utf8",
    )
    print(case, len(book.at()["nodes"]), len(book.at()["edges"]), flush=True)


def run(client, model):
    OUT.mkdir(exist_ok=True, parents=True)
    (OUT / "config.json").write_text(
        json.dumps({"model": model, "system": SYSTEM}, ensure_ascii=False, indent=2),
        encoding="utf8",
    )
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda k: write_case(client, model, k), DIALOGUES))


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
