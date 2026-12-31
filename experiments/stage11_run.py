"""Short, independent dialogues. No scoring keys are available to the writer."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from yisheng.cognition import Cognition

if __package__:
    from .stage10_repair import ask
else:
    from stage10_repair import ask

OUT = Path(__file__).resolve().parent / "stage11"
SYSTEM = """你维护单一话题的认知层。原话是用户说过的内容，未必是事实。旧认知是可撤销的解释，不能当作证据。自行提炼这段对话主要在谈的对象和当前可以成立的认识，检查是否有误会、转述、玩笑、范围变化或对旧纠正的撤销。不要盲信最新一句，也不要推断人格。不要把别的主题混进来。无关或没有改变理解就只返回 {}。
有变化只返回一个JSON对象，字段 claim 是当前独立可读的认识，明确主体、适用范围和仍待确认的点；state 从 推断、确认、存疑、冲突、撤销 中选一个，确认仅表示有明确陈述支持；refs 是支撑当前解释的原话轮号数组；against 是与之相反或被推翻的原话轮号数组，冲突时必须列出，其他时候可为空；why 用一句话简述改变的证据。只能引用原话的整数轮号，各数组内部不重复，同一轮包含多条陈述时可同时用于两方，refs非空，合起来必须包含本轮。不要用认知版本号代替原话轮号。"""
DIALOGUES = {
    "yao": [
        "阿遥开了一家花店。",
        "阿遥还在机场修飞机。",
        "今天花店老板阿遥和修飞机的阿遥在我家碰面了，两个人各带了一份礼物。",
        "哈哈，我开玩笑的！其实只有一个阿遥，他穿着维修服来花店，我调侃他的两个身份终于碰面了，礼物也是我编的。",
        "他确实有个双胞胎弟弟，也在机场上班。",
        "刚才看了合照才想起来，之前我把兄弟俩的工作混了。哥哥阿遥只经营花店，修飞机的是弟弟阿澈。",
        "晚饭吃的是番茄面。",
    ],
    "preference": [
        "今天加班累坏了，别帮我想办法，让我安静会儿。",
        "又是加班，我只想吐槽，你听着就好。",
        "今天工作也很累，明早要交稿，快帮我安排一下先做什么。",
        "我不是一直讨厌建议。只是我说想吐槽时，别急着给方案；我明确求助时，请帮我拆步骤。",
        "朋友觉得所有加班的人都不想听建议。",
        "刚下班，今天好累。",
    ],
    "room": [
        "培训负责人在群里通知周五去东楼301开会。",
        "另一个负责人发邮件说同一场会改到西楼202了，可群里的负责人坚持说没改，俩人都说自己核对过。",
        "有人猜测可能要去北楼，不过他没看通知。",
        "主办方刚发了盖章的更正，周五这场最终在西楼202，东楼的群消息作废。",
        "我翻到旧截图，上面果然写着东楼301。",
        "主办方刚撤回了西楼的更正，说会场还没有确定，等新通知。",
    ],
    "handoff": [
        "小何喜欢潜水，小叶喜欢攀岩。",
        "小叶拿到了潜水证，还买了登山杖。",
        "我说错了，拿潜水证的是小何。登山杖确实是小叶买的。",
        "等等，我把两张证混了。刚看了证上的姓名，潜水证的确是小叶的，小何拿的是救生员证。",
        "小何上周去了海岛。",
        "我今天又看了一遍两张证，姓名和证种都没变。",
    ],
}


def write_case(client, model, case):
    ledger = Cognition()
    steps = []
    for q in DIALOGUES[case]:
        attempts = []
        for _ in range(3):

            def propose(ctx, attempts=attempts):
                if attempts:
                    ctx["上次结构错误"] = attempts[-1]["error"]
                raw, usage = ask(client, model, SYSTEM, ctx)
                attempts.append({"raw": raw, "usage": usage})
                return raw

            try:
                version = ledger.observe(q, propose)
                break
            except ValueError as exc:
                if not attempts:
                    raise
                attempts[-1]["error"] = str(exc)
        else:
            version = ledger.observe(q, lambda ctx: {})
        steps.append(
            {
                "quote": q,
                "decision": attempts[-1]["raw"] if version else {},
                "attempts": attempts,
                "version": version,
            }
        )
    (OUT / (case + ".json")).write_text(
        json.dumps(steps, ensure_ascii=False, indent=2), encoding="utf8"
    )
    print(case, len(ledger.context()["认知版本"]), flush=True)


def run(client, model):
    OUT.mkdir(parents=True, exist_ok=True)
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
