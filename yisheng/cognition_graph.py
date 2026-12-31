"""Append-only cognitive graph. Node IDs and source utterance numbers are separate."""

from copy import deepcopy

RELATIONS = ("支持", "反驳", "补充", "限定", "撤销")


class CognitiveGraph:
    def __init__(self):
        self._quotes = []
        self._nodes = {}
        self._edges = []

    def quotes(self):
        return dict(enumerate(self._quotes, 1))

    def append(self, quote, proposal):
        """Apply a validated batch atomically. Incoming edges point backwards."""
        n = len(self._quotes) + 1
        if not isinstance(proposal, dict) or set(proposal) - {"nodes", "edges"}:
            raise ValueError("expected nodes and edges")
        items = proposal.get("nodes", [])
        links = proposal.get("edges", [])
        if not isinstance(items, list) or not isinstance(links, list):
            raise TypeError("expected arrays")
        new = {}
        for item in items:
            if not isinstance(item, list) or len(item) != 3:
                raise ValueError("node must be [id,claim,quote fragment]")
            key, claim, fragment = item
            expected = f"C{len(self._nodes) + len(new) + 1}"
            if key != expected or not isinstance(claim, str) or not claim.strip():
                raise ValueError(f"expected {expected} and nonempty claim")
            if (
                not isinstance(fragment, str)
                or not fragment.strip()
                or fragment not in quote
            ):
                raise ValueError(f"{key} needs exact substring of current quote")
            new[key] = {"turn": n, "claim": claim, "evidence": fragment}
        edges = []
        for edge in links:
            if (
                not isinstance(edge, list)
                or len(edge) != 3
                or not all(isinstance(k, str) for k in edge)
            ):
                raise ValueError("edge must be [source,relation,target]")
            src, kind, dst = edge
            if (
                src not in new
                or kind not in RELATIONS
                or dst not in self._nodes
                or edge in edges
            ):
                raise ValueError(f"invalid edge {edge}, only new to previous nodes")
            edges.append(edge.copy())
        self._quotes.append(quote)
        self._nodes.update(new)
        self._edges.extend(edges)

    def at(self, turn=None):
        """Retain withdrawals across later reversals. Reassertions need fresh evidence."""
        n = len(self._quotes) if turn is None else turn
        if not 0 <= n <= len(self._quotes):
            raise ValueError("turn out of range")
        nodes = {k: deepcopy(m) for k, m in self._nodes.items() if m["turn"] <= n}
        edges = [e.copy() for e in self._edges if e[0] in nodes]
        for src, kind, dst in edges:
            if kind == "撤销":
                nodes[dst].setdefault("withdrawn", nodes[src]["turn"])
        for src, kind, dst in edges:
            if (
                kind != "撤销"
                and "withdrawn" not in nodes[src]
                and "withdrawn" not in nodes[dst]
            ):
                nodes[dst].setdefault("incoming", {}).setdefault(kind, []).append(src)
        return {"nodes": nodes, "edges": edges}

    def linked(self, key, turn=None):
        """Inspect incoming evidence by type, including original source fragments."""
        nodes = self.at(turn)["nodes"]
        node = nodes[key]
        return {
            kind: [
                {"id": src, **nodes[src]}
                for src in node.get("incoming", {}).get(kind, [])
            ]
            for kind in RELATIONS
            if kind != "撤销"
        }

    def compact(self, turn=None, *, edges=True, letters=False):
        view = self.at(turn)
        if letters:

            def tag(k):
                number = int(k[1:])
                result = ""
                while number:
                    number, digit = divmod(number - 1, 26)
                    result = chr(65 + digit) + result
                return result

            data = {
                "认知节点": {
                    tag(k): {"原话轮号": m["turn"], "认知": m["claim"]}
                    for k, m in view["nodes"].items()
                }
            }
            if edges:
                data["关系（新→旧，撤销保留历史）"] = [
                    [tag(a), rel, tag(b)] for a, rel, b in view["edges"]
                ]
                data["已撤销编号"] = [
                    tag(k) for k, m in view["nodes"].items() if "withdrawn" in m
                ]
            return data
        data = {
            "节点（编号、原话轮号、认知）": [
                [k, m["turn"], m["claim"]] for k, m in view["nodes"].items()
            ]
        }
        if edges:
            data["关系（新→旧，撤销保留历史）"] = view["edges"]
            data["已撤销编号"] = [
                k for k, m in view["nodes"].items() if "withdrawn" in m
            ]
        return data
