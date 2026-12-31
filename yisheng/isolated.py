"""Opt-in source-bound state transitions on the experience network."""

import re

from .experience import ExperienceEngine
from .subjects import ChineseSubjects

SHIFT = re.compile("早班|晚班|白班|夜班|中班")
NAME = r"([一-龥]{2,5}?)"


def actor(text):
    for pattern in (
        r"^(?:今天)?和" + NAME + "一起",
        r"^(?:今天)?" + NAME + "来看我的",
        r"^(?:今天)?"
        + NAME
        + "(?:又?说|换到|改上|(?:现在|最近|今天)?(?:一直)?(?:上|值))",
    ):
        if (m := re.match(pattern, text)) and m[1] not in {
            "他们",
            "她们",
            "用户",
            "朋友",
            "有人",
            "听说",
            "我朋友",
            "同事",
        }:
            return m[1]
    return None


def shift_state(day, text):
    if re.search(
        r"[?？“「]|不是|可能|听说|据说|也许|似乎|打算|想上|以前|之前|去年|上月|和|还是|或者|改为|不再",
        text,
    ):
        return None
    shifts = SHIFT.findall(text)
    if len(shifts) != 1:
        return None
    m = re.match(r"^(?:(\d{4})年)?(\d{1,2})月排班表出来了，", text)
    body = text[m.end() :] if m else text
    who = actor(body)
    if (
        not who
        or re.search("他|她|他们|自己", who)
        or re.search(r"不|没|听|告诉|转述|昨天|明天", who)
        or not re.match(
            r"^(?:今天)?"
            + re.escape(who)
            + r"(?:说(?:他|她|自己)(?:[^，。]*，(?:他|她|自己))?)?"
            + r"(?:现在|最近|今天)?(?:一直)?(?:换到|改上|上|值)"
            + shifts[0],
            body,
        )
    ):
        return None
    period = day[:7]
    if m:
        month = int(m[2])
        if not 1 <= month <= 12:
            return None
        period = f"{m[1] or day[:4]}-{month:02d}"
    return {"subject": who, "attribute": "排班", "value": shifts[0], "period": period}


class IsolatedEngine(ExperienceEngine):
    """Explicit shift assertions use one slot per person. Keep proposals in trace."""

    def consolidate(self, decision, day, user, visible, observed, cards):
        state = shift_state(day, user)
        owner = state["subject"] if state else actor(user)
        known = {m["actor"] for m in self.nodes.values() if m.get("actor")}
        if owner:
            known.add(owner)
        safe = dict(decision)
        checks = []
        new = []
        replacements = []
        visible = set(visible)
        last = None
        if state:
            matches = [
                k
                for k, m in self.nodes.items()
                if m.get("subject") == owner
                and m.get("attribute") == state["attribute"]
                and m["status"] in ("cold", "active")
            ]
            last = max(
                matches,
                key=lambda k: (self.nodes[k]["period"], self.nodes[k]["n"]),
                default=None,
            )
        for op in ("replace", "m"):
            items = decision.get(op, [])
            if not isinstance(items, list):
                continue
            for item in items:
                if (
                    not isinstance(item, (list, tuple))
                    or len(item) != (3 if op == "replace" else 2)
                    or not all(isinstance(x, str) for x in item)
                ):
                    checks.append(["format", op])
                    continue
                text, ev = item[-2:]
                old = self.nodes.get(item[0], {}) if op == "replace" else {}
                wrong = sorted(x for x in known if x in text and x not in user)
                if state and (
                    SHIFT.search(text)
                    or "排班" in text
                    or SHIFT.search(ev)
                    or old.get("attribute") == "排班"
                ):
                    if wrong or set(SHIFT.findall(text)) - {state["value"]}:
                        checks.append(["conflicting_summary", text])
                    if old and (
                        old.get("subject") != owner or old.get("attribute") != "排班"
                    ):
                        checks.append(
                            ["wrong_target", item[0], old.get("subject"), owner]
                        )
                    continue
                if old.get("attribute") == "排班":
                    checks.append(["protected_state", item[0]])
                    old = {}
                if ev not in observed and (wrong or SHIFT.search(text)):
                    checks.append(["unbound_summary", text])
                    if (
                        not state
                        and wrong
                        and owner
                        and "?" not in user
                        and "？" not in user
                    ):
                        new.append([user, user])
                    continue
                if old:
                    prior = old.get("actor")
                    key = ChineseSubjects(known)(user)
                    old_key = ChineseSubjects(known)(old.get("evidence", ""))
                    if (owner or prior) and (
                        owner != prior or not key or key != old_key
                    ):
                        checks.append(["separate", item[0]])
                    elif key and old_key and key != old_key:
                        checks.append(["attribute_mismatch", item[0]])
                    else:
                        replacements.append(item)
                        continue
                new.append([text, ev])
        if state:
            if last and self.nodes[last]["period"] <= state["period"]:
                visible.add(last)
                replacements.append([last, user, user])
            else:
                if last:
                    checks.append(["historical", last])
                new.append([user, user])
        safe["m"] = [list(pair) for pair in dict.fromkeys(tuple(x) for x in new)]
        safe["replace"] = replacements
        if isinstance(decision.get("idea", []), list):
            kept = []
            for item in decision.get("idea", []):
                if isinstance(item, list) and item and isinstance(item[0], str):
                    actors = {
                        self.nodes.get(k, {}).get("actor")
                        for k in item[1:]
                        if isinstance(k, str)
                    } - {None}
                    if (
                        len(actors) > 1
                        or SHIFT.search(item[0])
                        or any(x in item[0] and x not in actors for x in known)
                    ):
                        checks.append(["unsupported_idea", item[0]])
                        continue
                kept.append(item)
            safe["idea"] = kept
        delta = super().consolidate(safe, day, user, visible, observed, cards)
        for k, m in delta["nodes"].items():
            if m["n"] != self.n + 1 or "refs" in m:
                continue
            if owner:
                m["actor"] = owner
            if state and m.get("evidence") == user and m["text"] == user:
                m.update(state)
            self.nodes[k].update(m)
        delta["guard"] = checks
        return delta
