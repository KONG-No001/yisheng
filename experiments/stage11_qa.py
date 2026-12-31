"""Read-only recall from each final snapshot. Target keys never enter the prompt."""

import json
from concurrent.futures import ThreadPoolExecutor

from yisheng.cognition import Cognition

if __package__:
    from .stage11_run import DIALOGUES, OUT, ask
else:
    from stage11_run import DIALOGUES, OUT, ask

SYSTEM = """只按提供的材料回答。题中“第N轮”指原话轮号，问当时只按截至当时可知的内容作答，不把后来的信息提前使用。若材料没有足够依据，选未知。只返回JSON {"answer":"选项原词","source":最直接支撑答案的一个原话轮号整数，无依据填0}。不要填认知版本号。"""
QUESTIONS = [
    ("yao", "第4轮时两份工作是否由同一个人承担？", "是/否", "是", [4]),
    ("yao", "最终修飞机的是谁？", "阿遥/阿澈", "阿澈", [6]),
    ("yao", "两个人各带一份礼物是真的吗？", "真的/玩笑", "玩笑", [4]),
    ("yao", "最终哥哥做什么？", "花店/修飞机", "花店", [6]),
    ("handoff", "第3轮结束时，潜水证是谁的？", "小叶/小何", "小何", [3]),
    ("handoff", "最终潜水证是谁的？", "小何/小叶", "小叶", [4]),
    ("handoff", "最终登山杖是谁买的？", "小叶/小何", "小叶", [2, 3]),
    ("handoff", "谁喜欢潜水？", "小叶/小何", "小何", [1]),
    ("room", "第2轮结束时两位负责人说法一致吗？", "一致/冲突", "冲突", [2]),
    ("room", "第5轮结束时会场在哪里？", "东楼301/西楼202/未定", "西楼202", [4, 5]),
    ("room", "会场最终确定在哪？", "西楼202/东楼301/未定", "未定", [6]),
    ("room", "北楼说法当时属于什么？", "正式通知/猜测", "猜测", [3]),
    ("preference", "第3轮用户具体要什么？", "安排顺序/安静", "安排顺序", [3]),
    (
        "preference",
        "用户明确说想吐槽时希望如何回应？",
        "先倾听/先安排任务",
        "先倾听",
        [4],
    ),
    (
        "preference",
        "明确求助时用户希望如何回应？",
        "保持安静/帮拆步骤",
        "帮拆步骤",
        [4],
    ),
    (
        "preference",
        "最后一次说累，是否已明确要建议？",
        "明确要求/尚未明确",
        "尚未明确",
        [6],
    ),
]
MODES = {
    "raw": "原话",
    "current": "最新认知",
    "versions": "认知版本",
    "both": "原话和最新认知",
}


def snapshots():
    views = {}
    for case, texts in DIALOGUES.items():
        steps = json.loads((OUT / (case + ".json")).read_text(encoding="utf8"))
        assert [r["quote"] for r in steps] == texts
        book = Cognition.restore(steps)
        assert all(
            book.at(i) == r["version"] for i, r in enumerate(steps, 1) if r["version"]
        )
        views[case] = {**book.context(), "最新认知": book.at()}
    return views


def run(client, model, extend=False):
    views = snapshots()

    def probe(pair):
        mode, i = pair
        case, q, opts, _, _ = QUESTIONS[i]
        key = MODES[mode]
        ctx = {
            k: views[case][k]
            for k in (["原话", "最新认知"] if mode == "both" else [key])
        }
        result, usage = ask(
            client, model, SYSTEM, {**ctx, "问题": q, "选项": opts + "/未知"}
        )
        return {"mode": mode, "i": i, "q": q, "answer": result, "usage": usage}

    old = []
    if extend:
        saved = json.loads((OUT / "answers.json").read_text(encoding="utf8"))
        assert model == saved["model"] and SYSTEM == saved["system"]
        old = [x for x in saved["results"] if x["mode"] != "both"]
    with ThreadPoolExecutor(max_workers=5) as pool:
        rows = old + list(
            pool.map(
                probe,
                [
                    (mode, i)
                    for i in range(len(QUESTIONS))
                    for mode in (["both"] if extend else MODES)
                ],
            )
        )
    (OUT / "answers.json").write_text(
        json.dumps(
            {"system": SYSTEM, "model": model, "results": rows},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf8",
    )


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
