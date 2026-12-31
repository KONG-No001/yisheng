"""Reversible person clusters over immutable, turn-addressed evidence."""

from itertools import combinations


class IdentityLedger:
    def __init__(self):
        self.turns = []
        self.facts = {}
        self.people = []
        self.pending = []

    def view(self):
        return {
            "facts": dict(self.facts),
            "people": [[name, ids.copy()] for name, ids in self.people],
            "pending": list(self.pending),
        }

    def relations(self):
        return {pair for _, ids in self.people for pair in combinations(sorted(ids), 2)}

    def apply(self, text, decision):
        """Validate a complete proposed partition before replacing the materialized view."""
        n = len(self.turns) + 1
        facts = self.facts.copy()
        fact = decision["fact"]
        if not isinstance(fact, str) or fact not in text:
            raise ValueError("unquoted fact")
        if fact:
            facts[n] = fact
        people = decision["people"]
        pending = decision["pending"]
        if not isinstance(people, list) or not isinstance(pending, list):
            raise TypeError("expected lists")
        assigned = pending.copy()
        labels = set()
        for label, ids in people:
            if (
                not isinstance(label, str)
                or not label.strip()
                or label in labels
                or not isinstance(ids, list)
                or not ids
            ):
                raise ValueError("bad cluster")
            labels.add(label)
            assigned.extend(ids)
        if any(type(i) is not int for i in assigned) or sorted(assigned) != sorted(
            facts
        ):
            raise ValueError("each fact must occur exactly once")
        before = self.relations()
        self.turns.append(text)
        self.facts = facts
        self.people = [[label, ids.copy()] for label, ids in people]
        self.pending = pending.copy()
        after = self.relations()
        return {"revoked": sorted(before - after), "joined": sorted(after - before)}
