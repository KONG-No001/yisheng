"""Optional verbatim experience nodes in the existing memory graph."""

from .engine import Engine


class ExperienceEngine(Engine):
    """E nodes are source snapshots linked to accepted facts, never extra evidence."""

    def consolidate(self, decision, day, user, visible, observed, cards):
        delta = super().consolidate(decision, day, user, visible, observed, cards)
        turn = self.n + 1
        refs = [
            k
            for k, m in delta["nodes"].items()
            if m["n"] == turn
            and m.get("evidence")
            and m["evidence"] not in observed
            and m["evidence"] in user
            and m["status"] == "active"
        ]
        if refs:
            key = f"E{turn}"
            node = {
                "kind": "experience",
                "day": day,
                "n": turn,
                "text": user,
                "refs": refs,
                "status": "cold",
            }
            self.nodes[key] = node
            delta["nodes"][key] = node.copy()
            self.vec[key] = self.encode([user])[0]
            self.matrix = None
        return delta

    def recall(self, q, limit=4, *, experiences=True):
        if limit < 1:
            return []
        # Both an original and any of its facts can match. Charge one slot
        # per episode. Engine invalidates refs on replacement, including E.
        ranked = super().recall(q, len(self.nodes))
        if not experiences:
            return [k for k in ranked if self.nodes[k].get("kind") != "experience"][
                :limit
            ]
        sources = {
            ref: k
            for k in ranked
            if self.nodes[k].get("kind") == "experience"
            for ref in self.nodes[k]["refs"]
        }
        return list(dict.fromkeys(sources.get(k, k) for k in ranked))[:limit]

    def timeline(self, hits, limit=4):
        """Render historical quotes only alongside their latest replacements."""
        source = {
            r: k
            for k, m in self.nodes.items()
            if m.get("kind") == "experience"
            for r in m["refs"]
        }
        result = {}

        def latest(k):
            while self.nodes[k].get("next"):
                k = self.nodes[k]["next"]
            return k

        def include(k):
            if k in result or len(result) >= limit:
                return
            m = self.nodes[k]
            if m.get("kind") != "experience":
                if m["status"] not in ("invalid", "superseded"):
                    result[k] = m["text"]
                return
            updates = [latest(r) for r in m["refs"] if self.nodes[r].get("next")]
            if m["status"] == "invalid" and not updates:
                return
            for new in updates:
                include(source.get(new, new))
            if len(result) < limit:
                label = "历史原话，部分状态已更新" if updates else "用户原话"
                result[k] = f"{m['day']} {label}：{m['text']}"

        for k in hits:
            m = self.nodes[k]
            include(source.get(k, k))
            for ref in m["refs"] if m.get("kind") == "experience" else [k]:
                old = self.nodes[ref].get("prev")
                if old in source:
                    include(source[old])
            if len(result) >= limit:
                break
        return result
