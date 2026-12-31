"""Append-only review ledger over CognitiveGraph nodes."""

from copy import deepcopy

from .cognition_graph import CognitiveGraph


class PendingGraph:
    def __init__(self):
        self.graph = CognitiveGraph()
        self.history = {}

    def at(self, turn=None):
        view = self.graph.at(turn)
        view["pending"] = []
        view["rejected"] = []
        for edge, log in self.history.items():
            visible = [x for x in log if turn is None or x[0] <= turn]
            if not visible:
                continue
            day, status, _ = visible[-1]
            bucket = {"成立": "edges", "证据不足": "pending", "不成立": "rejected"}[
                status
            ]
            view[bucket].append(list(edge))
            _src, kind, dst = edge
            if status == "成立" and kind == "撤销":
                node = view["nodes"][dst]
                node["withdrawn"] = min(day, node.get("withdrawn", day))
        return view

    def prepare(self, quote, proposal):
        check = deepcopy(self.graph)
        check.append(quote, proposal)
        return check.at()["nodes"], self.at()["pending"] + proposal.get("edges", [])

    def append(self, quote, proposal, decisions):
        """Require exactly one verdict per pending or newly proposed edge."""
        _, edges = self.prepare(quote, proposal)
        day = len(self.graph.quotes()) + 1
        updates = {}
        for edge, (status, evidence) in zip(edges, decisions, strict=True):
            key = tuple(edge)
            if status not in ("成立", "不成立", "证据不足"):
                raise ValueError("invalid verdict")
            if (
                key in self.history
                and status != "证据不足"
                and (not evidence.strip() or evidence not in quote)
            ):
                raise ValueError("missing new evidence")
            updates[key] = (day, status, evidence)
        self.graph.append(quote, {"nodes": proposal.get("nodes", [])})
        for key, item in updates.items():
            self.history.setdefault(key, []).append(item)
