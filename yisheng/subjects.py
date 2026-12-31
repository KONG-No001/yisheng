"""Opt-in evidence checks for Chinese event writes. No model or global name list."""

import re

from .windowed import WindowedEngine


class ChineseSubjects:
    """A small domain adapter. Return (owner, attribute) or None for uncertain claims."""

    def __init__(self, names=()):
        self.names = set(names)

    def __call__(self, text):
        if not text or re.search(r"[？?「“]|转述|不是|而是", text):
            return None
        # Visitors are not the owner of the described plant.
        plant = re.search(r"来看(?:我|用户)的([一-龥]{1,6})[，。]", text)
        if plant:
            return ("用户的" + plant[1], "植物状态")
        project = re.search(r"(?:^|[，。])([一-龥]{2,6})项目延期", text)
        if project:
            return (project[1], "项目延期原因")
        names = {name for name in self.names if name in text}
        if len(names) > 1 or re.search(
            "听说|说我|说你|告诉我|的朋友|我朋友|他说|她说", text.split("，")[0]
        ):
            return None
        if names:
            owner = next(iter(names))
            if not re.match(
                r"(?:[0-9]+月排班表出来了，)?" + re.escape(owner), text
            ) or re.search(r"[，。](?:我|用户|你)", text):
                return None
        elif text.startswith(("我", "用户")):
            owner = "用户"
        elif text.startswith(("你", "助手")):
            owner = "助手"
        else:
            return None
        if re.search("早班|晚班|白班|夜班|排班|班次", text):
            return (owner, "排班")
        if "打算" in text:
            return (owner, "计划")
        if re.search("累|疲惫|耗空", text):
            return (owner, "疲劳")
        return None


class SubjectEngine(WindowedEngine):
    """Only allow explicit matching evidence keys to replace an existing fact."""

    policy = (
        WindowedEngine.policy
        + """
区分叙述者、被描述的人和事物。证据应包含完整主体和属性。人物或属性不明确时保留独立原话，不猜测代词指向。联想不代表两者为同一人。"""
    )

    def __init__(self, *args, identify=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.identify = identify if identify is not None else ChineseSubjects()

    def _history(self, ids):
        rows = super()._history(ids)
        # Keep associations available but label attribution from evidence, never the summary.
        for row in rows.values():
            evidence = row.get("evidence", "")
            if not evidence or evidence in self.data:
                continue
            owner = self.identify(evidence)
            if not owner:
                row["subject"] = None
                row["text"] = evidence
            else:
                row["subject"], row["attribute"] = owner
                if self.identify(row["text"]) != owner:
                    row["text"] = evidence
                    row["summary_conflict"] = True
        return rows

    def consolidate(self, decision, day, user, visible, observed, cards):
        safe = dict(decision)
        notes = []
        extra = []
        for op in ("replace", "m", "idea"):
            items = decision.get(op, [])
            if not isinstance(items, list):
                continue
            kept = safe[op] = []
            for item in items:
                if not isinstance(item, (list, tuple)) or not all(
                    isinstance(x, str) for x in item
                ):
                    notes.append([op, "format"])
                    continue
                if op == "idea":
                    keys = {
                        self.identify(self.nodes.get(k, {}).get("evidence", ""))
                        for k in item[1:]
                    }
                    if (
                        len(keys) != 1
                        or None in keys
                        or self.identify(item[0]) not in keys
                    ):
                        notes.append([op, "unverified sources"])
                        continue
                elif len(item) == (3 if op == "replace" else 2):
                    text, ev = item[-2:]
                    if ev in observed and text.strip():
                        quote = observed[ev]["quote"]
                        if op == "replace":
                            if item[0] not in visible:
                                kept.append(item)
                                continue
                            extra.append([quote, ev])
                            notes.append([op, "separate observation"])
                            continue
                        item = [quote, ev]
                    elif ev and ev in user and text.strip():
                        key = self.identify(ev)
                        if key != self.identify(user):
                            key = None
                        if op == "replace" and item[0] in visible:
                            old = self.nodes.get(item[0], {})
                            prior = self.identify(old.get("evidence", ""))
                            if (
                                old.get("status") not in ("active", "cold")
                                or "refs" in old
                            ):
                                kept.append(item)
                                continue
                            if not key or key != prior:
                                # Preserve the utterance without invalidating prior ideas.
                                extra.append([ev, ev] if key else [user, user])
                                notes.append([op, "separate", item[0], prior, key])
                                continue
                        if not key or self.identify(text) != key:
                            notes.append([op, "literal", ev])
                            literal = ev if key else user
                            item = [*item[:-2], literal, literal]
                kept.append(item)
        if extra:
            if not isinstance(safe.get("m"), list):
                notes.append(["m", "format"])
                safe["m"] = []
            safe["m"].extend(extra)
        delta = super().consolidate(safe, day, user, visible, observed, cards)
        delta["subject_checks"] = notes
        return delta
