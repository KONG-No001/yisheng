"""Provenance graph for derived claims. Original observations are the only witnesses."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Node:
    day: int
    text: str
    parents: tuple[str, ...]
    roots: frozenset[str]
    kind: str


class Ledger:
    def __init__(self):
        self.nodes = {}
        self.children = {}
        self.history = {}
        self.seen = set()
        self.log = []

    def add(self, key, node, status):
        if key in self.nodes or not node.text.strip():
            raise ValueError("invalid or duplicate node")
        self.nodes[key] = node
        self.history[key] = [(node.day, status)]
        self.children[key] = set()
        for p in node.parents:
            self.children[p].add(key)

    def observe(self, key, day, text):
        self.add(key, Node(day, text, (), frozenset([key]), "original"), "原话")

    def derive(self, key, day, text, parents, kind="hypothesis", legacy=False):
        if not parents or any(self.nodes[p].day > day for p in parents):
            raise ValueError("missing or future premise")
        roots = frozenset().union(*(self.nodes[p].roots for p in parents))
        state = "旧库可见" if legacy else "隔离"
        if any(self.state(p) in ("已撤销", "连带失效") for p in parents):
            state = "连带失效"
        self.add(key, Node(day, text, tuple(parents), roots, kind), state)

    def sources(self, k, day=None):
        """Union original root IDs including dated validations inherited at creation."""
        node = self.nodes[k]
        if day is not None and day < node.day:
            return frozenset()
        roots = set(node.roots)
        for parent in node.parents:
            roots.update(self.sources(parent, node.day))
        for event in self.log:
            if (
                event["key"] == k
                and event["result"] == "独立原话支持"
                and (day is None or event["day"] <= day)
            ):
                roots.add(event["source"])
        return frozenset(roots)

    def state(self, k, day=None):
        return next(
            (s for t, s in reversed(self.history[k]) if day is None or t <= day), None
        )

    def visible(self, k, day=None):
        return self.state(k, day) in ("旧库可见", "已验证", "已修正")

    def invalidate(self, k, day):
        todo = [k]
        visited = set()
        while todo:
            key = todo.pop()
            if key in visited:
                continue
            visited.add(key)
            self.history[key].append((day, "已撤销" if key == k else "连带失效"))
            todo.extend(sorted(self.children[key]))
        return sorted(visited)

    def review(self, k, witness, quote, verdict, verified, revision=""):
        claim = self.nodes[k]
        w = self.nodes[witness]
        day = w.day
        event = {
            "day": day,
            "key": k,
            "source": witness,
            "quote": quote,
            "verdict": verdict,
        }
        if w.kind != "original":
            reason = "派生内容无证明资格"
        elif day < self.history[k][-1][0]:
            reason = "证据早于当前版本"
        elif (
            not verified
            or verdict not in ("支持", "反驳")
            or not quote.strip()
            or quote not in w.text
        ):
            reason = "未取得有效证据"
        elif self.state(k) in ("原话", "已撤销", "连带失效"):
            reason = "保留历史"
        elif (k, witness) in self.seen:
            reason = "重复证据"
        elif verdict == "支持" and (
            witness in claim.roots
            or day <= claim.day
            or any(
                self.nodes[root].text.strip() == w.text.strip()
                for root in self.sources(k)
            )
        ):
            reason = "同源或非后续证据"
        elif verdict == "支持":
            self.seen.add((k, witness))
            self.history[k].append((day, "已验证"))
            reason = "独立原话支持"
        else:
            self.seen.add((k, witness))
            event["invalidated"] = self.invalidate(k, day)
            reason = "反驳撤销"
            if revision.strip():
                new = f"{k}@{day}"
                self.derive(new, day, revision, [witness], "revision")
                self.history[new].append((day, "已修正"))
                event["replacement"] = new
        event["result"] = reason
        self.log.append(event)
        return event
