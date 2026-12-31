"""Subject-scoped reads for explicit roster facts. Other queries retain hybrid retrieval."""

import re
from collections import defaultdict

from .hybrid import HybridIndex, window

MONTHS = ["一", "二", "三", "四", "五", "六", "七", "八", "九", "十", "十一", "十二"]


def numeric_month(query):
    return re.sub(
        r"(?<![一二三四五六七八九十])(十一|十二|[一二三四五六七八九十])月",
        lambda m: str(MONTHS.index(m[1]) + 1) + "月",
        query,
    )


class SubjectIndex(HybridIndex):
    def __init__(self, engine, *, chinese_months=True, facts_only=False):
        self.chinese_months = chinese_months
        super().__init__(engine, facts_only=facts_only)
        self.states = defaultdict(list)
        for k, m in engine.nodes.items():
            if m.get("attribute") and m.get("subject"):
                self.states[m["subject"], m["attribute"]].append(k)
        for keys in self.states.values():
            keys.sort(key=lambda k: (engine.nodes[k]["period"], engine.nodes[k]["n"]))

    def recall(self, query, year=None, limit=4):
        if self.engine.n != self.turn:
            raise RuntimeError("Rebuild SubjectIndex after observe()")
        if not re.search("排班|班次|什么班|早班|晚班|白班|夜班|中班", query):
            return super().recall(query, year, limit)
        if limit <= 0:
            return {}
        # Never guess the owner by embedding similarity. A roster lookup can
        # be empty, e.g. a known visitor with no shift assertion.
        names = sorted(
            {name for name, attr in self.states if attr == "排班" and name in query},
            key=query.index,
        )
        names = [
            name
            for name in names
            if not any(name != other and name in other for other in names)
        ]
        scope = window(numeric_month(query) if self.chinese_months else query, year)
        targets = []
        for name in names:
            keys = self.states[name, "排班"]
            if scope:
                keys = [
                    k
                    for k in keys
                    if (
                        self.engine.nodes[k]["period"]
                        if len(scope) == 7
                        else self.engine.nodes[k]["day"]
                    )
                    == scope
                ]
            if not keys:
                continue
            targets.append(
                keys
                if scope or re.search("之前|最初|变化|以前|历次", query)
                else keys[-1:]
            )
        result = {}
        # Newest first, round robin across people. State quotes are dated and
        # explicitly bounded to their subject and period.
        for depth in range(max(map(len, targets), default=0)):
            for keys in targets:
                if depth >= len(keys):
                    continue
                k = keys[-1 - depth]
                m = self.engine.nodes[k]
                flag = (
                    "历史排班"
                    if k != self.states[m["subject"], "排班"][-1]
                    else "最近排班"
                )
                result[k] = f"{m['day']} {flag}（{m['subject']}）：{m['text']}"
                if len(result) == limit:
                    return result
        return result
