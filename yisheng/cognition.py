"""An experimental second layer over a short stream of immutable utterances."""

from copy import deepcopy


class Cognition:
    """Single topic per instance. A version is a reading of evidence, never new evidence."""

    def __init__(self):
        self._quotes = []
        self._versions = []

    def context(self):
        return {
            "原话": dict(enumerate(self._quotes, 1)),
            "认知版本": deepcopy(self._versions),
        }

    def observe(self, quote, propose):
        ctx = self.context()
        n = len(self._quotes) + 1
        ctx["原话"][n] = quote
        ctx["本轮"] = n
        decision = propose(ctx)
        version = None
        if decision:
            if not isinstance(decision, dict):
                raise ValueError("decision")
            state = decision.get("state")
            if state not in ("推断", "确认", "存疑", "冲突", "撤销"):
                raise ValueError("state")
            if any(
                not isinstance(decision.get(k), str) or not decision[k].strip()
                for k in ("claim", "why")
            ):
                raise ValueError("claim")
            refs = decision.get("refs")
            against = decision.get("against", [])
            if not isinstance(refs, list) or not refs or not isinstance(against, list):
                raise ValueError("refs")
            ids = refs + against
            if (
                any(type(i) is not int or not 1 <= i <= n for i in ids)
                or n not in ids
                or len(set(refs)) != len(refs)
                or len(set(against)) != len(against)
            ):
                raise ValueError("invalid evidence")
            if state == "冲突" and not against:
                raise ValueError("missing counterevidence")
            version = {
                "v": len(self._versions) + 1,
                "turn": n,
                "state": state,
                "claim": decision["claim"],
                "why": decision["why"],
                "refs": refs.copy(),
                "against": against.copy(),
            }
        elif decision != {}:
            raise ValueError("decision")
        self._quotes.append(quote)
        if version:
            self._versions.append(version)
        return deepcopy(version)

    def at(self, turn=None):
        if turn is None:
            turn = len(self._quotes)
        return next(
            (deepcopy(v) for v in reversed(self._versions) if v["turn"] <= turn), None
        )

    @classmethod
    def restore(cls, steps):
        book = cls()
        for row in steps:
            book.observe(row["quote"], lambda _, row=row: row["decision"])
        return book
