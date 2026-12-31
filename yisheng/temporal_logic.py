"""Finite, positive Horn clauses with explicit signs and day variables."""

from collections import defaultdict
from dataclasses import dataclass


def variable(term):
    return isinstance(term, str) and term.startswith("?")


def bind(pattern, row, env):
    if len(pattern) != len(row):
        return None
    result = env.copy()
    for term, value in zip(pattern, row, strict=True):
        if variable(term):
            if result.setdefault(term, value) != value:
                return None
        elif term != value:
            return None
    return result


def ground(pattern, env):
    return tuple(env[t] if variable(t) else t for t in pattern)


@dataclass(frozen=True)
class Interval:
    """Closed interval of observed days, with no interpolation."""

    start: int
    end: int

    def __post_init__(self):
        if not 1 <= self.start <= self.end:
            raise ValueError("invalid day interval")

    def __contains__(self, day):
        return self.start <= day <= self.end


class Logic:
    def __init__(self, rules):
        self.rules = rules
        self.index = defaultdict(dict)
        self.proof = {}
        for rule in rules:
            bound = {x for atom in rule["if"] for x in atom if variable(x)}
            for atom in [*rule["if"], *rule.get("where", []), rule["then"]]:
                if variable(atom[0]) or any(
                    variable(t) and t not in bound for t in atom
                ):
                    raise ValueError("unsafe rule")
            if any(c[0] not in ("lt", "ne") for c in rule.get("where", [])):
                raise ValueError("unsupported comparison")

    def add(self, fact, reason):
        fact = tuple(fact)
        if any(variable(t) for t in fact):
            raise ValueError("ground atoms only")
        if fact not in self.proof:
            self.index[fact[0]][fact] = None
            self.proof[fact] = reason

    def joins(self, atoms, env, refs):
        if not atoms:
            yield env, refs
            return
        for row in tuple(self.index[atoms[0][0]]):
            match = bind(atoms[0], row, env)
            if match is not None:
                yield from self.joins(atoms[1:], match, [*refs, row])

    def close(self):
        while True:
            count = len(self.proof)
            for rule in self.rules:
                for env, refs in self.joins(rule["if"], {}, []):
                    for clause in rule.get("where", []):
                        op, a, b = ground(clause, env)
                        if not (a < b if op == "lt" else a != b):
                            break
                    else:
                        self.add(
                            ground(rule["then"], env),
                            {"rule": rule["name"], "from": refs},
                        )
            if len(self.proof) == count:
                return

    def quantify(self, subject, condition, conclusion, interval):
        """Evaluate C -> R on observed C-days only. Absence of R is unknown."""
        dates = {
            r[-1]
            for r in self.index["C"]
            if r[1:-1] == (subject, *condition, "+") and r[-1] in interval
        }
        yes, no, missing = [], [], []
        attr, value, sign = conclusion
        for day in sorted(dates):
            key = ("R", subject, attr, value)
            pos = (*key, sign, day) in self.proof
            neg = (*key, "-" if sign == "+" else "+", day) in self.proof
            if pos == neg:
                missing.append(day)
            elif pos:
                yes.append(day)
            else:
                no.append(day)
        return {
            "exists": "成立" if yes else "不成立" if no and not missing else "未知",
            "forall": "不成立" if no else "成立" if yes and not missing else "未知",
            "yes": yes,
            "no": no,
            "unknown": missing,
        }
