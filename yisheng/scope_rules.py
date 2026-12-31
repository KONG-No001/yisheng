"""Conservative scope checks for Chinese utterances. No model or corpus IDs."""

import re

UNIVERSAL = re.compile(r"总是|总|每次|每当|所有|一概|从不|无论|任何|永远|一律|全部")
PAST = re.compile(
    r"当时|那天|那次|那几次|那时候|当初|之前|上次|此前|先前|原来|曾经|过去|刚才说错|更正|纠正|澄清|记错|说错|其实是"
)
DURABLE = re.compile(r"一直|长期|持续|至今|尚未|还没|仍未|仍然|自从|目前|正在")
CHANGE = re.compile(
    r"变成|换成|换到|转为|改为|变为|不再|已经|终于|从此|开始|结束|后来|现在|恢复"
)
LOCAL = re.compile(r"今晚|今早|今天|此刻|当晚|本日|这会儿|刚刚")
EXPLICIT = re.compile(r"澄清|说错|记错|更正|纠正|并非|其实|不是|而是|从来|一向")


def normalize(value):
    return re.sub(r"[\s，。！？、：；的了]", "", value)


NUMBER = r"[零〇一二两三四五六七八九十百千万0-9]+"
AMOUNT = re.compile(
    rf"第{NUMBER}|{NUMBER}(?:遍|次|人|件|天|年|周|个月|小时|分钟|个|版|份|条|张|本|只|台)"
)


def check(item, day, text, quote, rows, action, *, counts=True):
    """Return every failed constraint. Day numbers refer to distinct daily messages."""
    errors = []
    actors = {
        row[1]
        for row in rows
        if len(row) == 7
        and row[0] == "事实"
        and row[6].strip()
        and row[6] in text
        and (row[6] in quote or quote in row[6])
    }
    if not actors and "我" in quote and not re.search("他说|她说|转述|告诉我", quote):
        actors = {"用户"}
    if actors != {item["subject"]}:
        errors.append("主体不符或无法唯一确定")
    claim = item["claim"]
    scope = item["time"]
    quant = item["quantifier"]
    condition = item["condition"]
    universal = bool(UNIVERSAL.search(quant))
    retro = bool(PAST.search(text))
    limited = scope in ("本日", "当日", "今天", "今晚", "过去", "此前") or bool(
        LOCAL.search(claim)
    )
    if day <= item["day"]:
        errors.append("缺少后续证据")
    if action == "演变":
        if not (
            DURABLE.search(claim + item["cue"] + quant)
            or scope in ("至今", "持续", "长期")
        ) or not CHANGE.search(quote):
            errors.append("缺少持续状态或变化标记")
        if LOCAL.search(claim) and not DURABLE.search(claim):
            errors.append("单日状态不能跨日演变")
    elif limited and not retro and scope not in ("未来", "一般"):
        errors.append("跨日单次事件缺少回指")
    if action == "否定" and not universal and limited and not EXPLICIT.search(text):
        errors.append("缺少原时段纠错")
    if condition not in ("无", "无条件", "不限", "不适用", "未说明"):
        needed = normalize(condition).removesuffix("时")
        spans = [
            normalize(row[2])
            for row in rows
            if len(row) == 7
            and row[0] == "事实"
            and row[1] == item["subject"]
            and row[6] in quote
        ]
        if not needed or (needed not in normalize(quote) and needed not in spans):
            errors.append("未覆盖原条件")
    if universal:
        if action == "证实" and (not UNIVERSAL.search(quote) or "？" in quote):
            errors.append("单例不能证明全称")
        if action == "否定":
            pred = re.split(UNIVERSAL, claim)[-1].split("，")[-1]
            negative = bool(re.search("从不|不|没", pred) or "从不" in quant)
            core = normalize(re.sub(r"^(都|不|没|没有|从不|会|想)+", "", pred))
            if (
                len(core) < 2
                or core not in normalize(quote)
                or negative
                == bool(re.search(r"不|没|并非", normalize(quote).split(core)[0][-5:]))
            ):
                errors.append("缺少同谓词反例")
        if action == "演变":
            errors.append("全称规律不能按状态更新")
    if (
        quant in ("有时", "有时候", "偶尔", "至少一次")
        and action == "否定"
        and not re.search("从来没|从未|一次也没|记错|说错", quote)
    ):
        errors.append("单例不能推翻存在命题")
    if (
        action == "限定"
        and item["kind"] == "事实"
        and not (EXPLICIT.search(text) or retro or universal)
    ):
        errors.append("缺少可限定的原断言")
    if action == "证实" and counts:
        needed_counts = set(AMOUNT.findall(claim))
        if needed_counts - set(AMOUNT.findall(quote)):
            errors.append("次数、数量或序号未逐字覆盖")
    return errors
