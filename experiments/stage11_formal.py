"""Online extraction from the same month. No future utterances or answer keys."""

import json
from pathlib import Path

if __package__:
    from .stage11_month import days, request
else:
    from stage11_month import days, request

OUT = Path(__file__).resolve().parent / "stage11" / "logic_month"
TRACE = OUT / "trace.json"
PROMPT = """把今天中文原话转成逻辑原子。仅用今天原话作证，历史只用于指代消解和统一相同概念的短名称。不作预测。输出 JSON {"facts":[["主体","类别","属性","值","+","逐字连续引文"]],"queries":[]}。每条一件事，最多7条。主体用用户或具体名字；转述按实际主体归属。类别：
C=当天事件背景或感受。将上位领域、具体事件、情绪分别列出，使用能跨日复用的属性和值，含义相同尽量沿用词表。R=明确表达的当次交互需求，归一化语义相同的请求，不把背景当请求。S=确实持续且同一时刻只有一个值的状态，属性要标清对象。F=其余事实、意向、计划、原因或历史回忆，计划和已完成分开。
第五列只用 + 或 -，明确否定用同一正向属性和值加 -。每个引文必须是今天原话的连续片段。不要把疑问、未提及或猜测当事实。遇到询问是否总是某种反应时，在 queries 返回 [["主体","背景属性","背景值","反应属性","反应值","正负号","问题逐字引文"]] 表达全称假说，优先复用已有词表。其它问题 queries 为空。所有字段均为非空字符串。"""


ABSTRACT = """输出 JSON {"facts":[["主体","类别","属性","值","+","今日逐字引文"]],"queries":[]}。只提取今天原话中的逻辑原子。昨天及之前仅为指代和概念归一提供参考。主体必须是用户或具体对象，转述不同主体要分开。一个值仅表达一个短概念，禁用完整句子、第一人称、时间副词、具体数量。同义词统一复用词表，用新词前先检查旧词。原文细节只在引文中保留。每条6个非空字符串，最多7条。
C 属性从 领域、活动、处境、感受 选择。每次尽可能同时提取宽领域和细活动、状态，具体措辞上升到能跨情境复用的类别。值用2至5字的概念。R 属性固定为 需求。只提明确表达的交互意图，抽象为行动类别，否定用同一个正向行动配负号。多个需求分别记录。S 表示可持续可变化的排他状态，属性为稳定维度，值为当前状态，属性不得含状态值，前后必须用同一个属性。F 其他事实、计划、原因、历史回忆，分清意向和已发生事实，勿从结果猜手段。符号只用 + 或 -。引文为今天原话连续片段。
疑问不能当事实。若询问是否总是某种反应，queries 写 [["主体","背景属性","背景值","需求","反应值","正负号","问题逐字引文"]]，优先沿用相同背景和需求类别；其它问题留空。不要预测。"""


TYPED = """输出 JSON {"facts":[["主体","类别","属性","值","+","今日逐字引文"]],"queries":[]}。只编码今日原话，历史仅用于指代消解。禁止从旧记录推算或补全。每条6个非空字符串，最多7条。主体写用户、姓名或对象本身。转述必须用实际主体。类别列只用大写 C R S F。符号仅 + 或 -。露出否定时用正向值配 -。逐字引用今天的连续原文。
C=背景，分行填写：属性 领域，值 工作、生活、学习、社交、健康、休闲 等；属性 活动，值为统一的简短行为类别；属性 感受，值为明确的情绪或身体状态。不要猜没说的感觉。
R=仅当前明确提出的交流要求。属性固定 需求。值从 交谈、建议、排序、安慰、回忆、解释、陪伴、其他 中选。要倾诉或听自己说是交谈+，要独处安静是交谈-。排序与建议独立。否定表达要标 -。没有明确要求就不写 R。
S=跨日状态，属性为不变的属性名，值为此时状态。更新时沿用原属性，属性不含具体取值。F=其他经历、原因和计划，计划不能当成结果。
疑问不产生事实。仅对含有明确全称量词的疑问输出 queries，每项七列 ["主体","原始背景属性","原始背景值","需求","值","+或-","逐字引文"]。其他疑问跳过。"""


def validate(raw, text):
    if not isinstance(raw, dict) or set(raw) - {"facts", "queries"}:
        raise ValueError("只允许 facts 和 queries")
    for key, size in [("facts", 6), ("queries", 7)]:
        for row in raw.get(key, []):
            if (
                not isinstance(row, list)
                or len(row) != size
                or not all(
                    isinstance(x, str) and x.strip() and not x.startswith("?")
                    for x in row
                )
            ):
                raise ValueError(f"{key} 每行需要{size}个非空字符串")
            if row[-1] not in text or row[-2] not in ("+", "-"):
                raise ValueError("核对符号和逐字引文")
            if key == "facts" and row[1] not in ("C", "R", "S", "F"):
                raise ValueError("类别为 C R S F")


def run(client, model, abstract=False):
    trace = OUT / "abstract.json" if abstract else TRACE
    if abstract == "typed":
        trace = OUT / "typed.json"
    OUT.mkdir(exist_ok=True, parents=True)
    data = (
        json.loads(trace.read_text(encoding="utf8"))
        if trace.exists()
        else {"model": model, "steps": []}
    )
    steps = data["steps"]
    texts = days()
    if (
        len(texts) != 30
        or data["model"] != model
        or [s["text"] for s in steps] != texts[: len(steps)]
    ):
        raise ValueError("checkpoint mismatch")
    for i in range(len(steps), len(texts)):
        vocab = sorted(
            {
                tuple(row[1:4])
                for s in steps
                for row in s["calls"][-1]["response"].get("facts", [])
            }
        )
        text = texts[i]
        ctx = {"历史原话": texts[:i], "已用类别属性值": vocab, "今天原话": text}
        calls = []
        if abstract or "？" in text:
            ctx["格式约束"] = (
                'facts 例子 [["用户","C","活动","阅读","+","读书"]]。类别严格使用大写英文字母 C、R、S 或 F。queries 例子 [["用户","活动","阅读","需求","陪伴","-","读书时总不要陪伴吗？"]]。queries 七列，倒数第二列只填一个 + 或 -。这些仅演示格式，禁止照抄。'
            )
        for _ in range(5):
            r = request(
                client,
                model,
                TYPED if abstract == "typed" else ABSTRACT if abstract else PROMPT,
                ctx,
            )
            calls.append(r)
            try:
                validate(r["response"], text)
                break
            except ValueError as e:
                ctx["校验错误"] = [str(e), "请重新生成，逐行核对格式", _]
        else:
            raise ValueError(ctx["校验错误"])
        steps.append({"text": text, "calls": calls})
        tmp = trace.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
        tmp.replace(trace)
        print(i + 1, len(r["response"].get("facts", [])), flush=True)


if __name__ == "__main__":
    import argparse

    from settings import make_client, model

    parser = argparse.ArgumentParser()
    parser.add_argument("--abstract", action="store_true")
    parser.add_argument("--typed", action="store_true")
    args = parser.parse_args()
    with make_client() as client:
        run(client, model, abstract="typed" if args.typed else args.abstract)
