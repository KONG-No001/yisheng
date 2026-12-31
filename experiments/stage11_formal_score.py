"""Walk forward: bind historical pairs to today's context before adding responses."""

import json
from collections import Counter, defaultdict

from yisheng.temporal_logic import Interval, Logic

if __package__:
    from .stage11_formal import OUT, days, validate
else:
    from stage11_formal import OUT, days, validate

GROUPS = {"trace": "自由词表", "abstract": "抽象词表", "typed": "受控词表"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def induce(db, contexts, day):
    # Ground the generic variable template for each observed condition and response.
    predicted = defaultdict(list)
    for _, who, k, v, sign in contexts:
        if sign != "+":
            continue
        for _, p, attr, c, a, r, pol, t in db.index["pair"]:
            if (who, k, v) != (p, attr, c) or t >= day:
                continue
            q = db.quantify(p, (k, v), (a, r, pol), Interval(1, day - 1))
            if (
                not q["no"]
                and q["yes"]
                and (k, v, q["yes"]) not in predicted[(p, a, r, pol)]
            ):
                predicted[(p, a, r, pol)].append((k, v, q["yes"]))
    return predicted


def replay(name, blind=False):
    prefixes = read(OUT / "blind.json")["steps"] if blind else None
    data = read(OUT / f"{name}.json")
    steps = data["steps"]
    assert [s["text"] for s in steps] == days() and len(steps) == 30
    db = Logic(read(OUT / "rules.json"))
    stats = Counter()
    daily = []
    hypotheses = []
    last = {}
    calls = []
    for n, s in enumerate(steps, 1):
        calls.extend(s["calls"])
        raw = s["calls"][-1]["response"]
        validate(raw, s["text"])
        atoms = {
            (kind, p, k, v, sign): quote
            for p, kind, k, v, sign, quote in raw.get("facts", [])
        }
        contexts = [a for a in atoms if a[0] == "C"]
        if blind:
            part = prefixes[n - 1]
            assert s["text"].startswith(part["prefix"])
            extracted = part["calls"][-1]["response"]
            validate(extracted, part["prefix"])
            contexts = [
                (kind, p, k, v, sign)
                for p, kind, k, v, sign, _ in extracted.get("facts", [])
                if kind == "C"
            ]
            suffix = s["text"][len(part["prefix"]) :]
            expected = {atom for atom, quote in atoms.items() if quote in suffix}
        else:
            expected = atoms
        predictions = induce(db, contexts, n)
        lookup = set()
        if blind:
            for context in contexts:
                lookup.update(last.get(context, ()))
            stats["查表相同日"] += set(predictions) == lookup
            for p, a, r, pol in lookup:
                pos = ("R", p, a, r, pol) in expected
                neg = ("R", p, a, r, "+" if pol == "-" else "-") in expected
                stats[
                    "查表未知" if pos == neg else "查表匹配" if pos else "查表相反"
                ] += 1
            for key in atoms:
                if key[0] == "C" and key[-1] == "+":
                    responses = {a[1:] for a in atoms if a[0] == "R" and a[1] == key[1]}
                    if responses:
                        last[key] = responses
        old = set(db.proof)
        for a, quote in atoms.items():
            db.add((*a, n), {"day": n, "quote": quote})
        today = []
        for (p, a, r, pol), sources in predictions.items():
            pos = ("R", p, a, r, pol) in expected
            neg = ("R", p, a, r, "+" if pol == "-" else "-") in atoms
            state = "未知" if pos == neg else "匹配" if pos else "相反"
            stats[state] += 1
            today.append([p, a, r, pol, sources, state])
        db.close()
        added = [
            x
            for x in db.proof
            if x not in old and x[0] in ("repeat", "contrast", "change", "variation")
        ]
        stats.update(x[0] for x in added)
        stats["atoms"] += len(atoms)
        for p, k, v, attr, r, sign, q in raw.get("queries", []):
            if any(t in q for t in ("总", "每次", "从不", "一律", "都", "所有")):
                hypotheses.append([n, p, k, v, attr, r, sign, q])
        queries = []
        for start, p, k, v, a, r, pol, q in hypotheses:
            queries.append(
                [start, q, db.quantify(p, (k, v), (a, r, pol), Interval(1, n))]
            )
        daily.append(
            {
                "day": n,
                "text": s["text"],
                "count": len(atoms),
                "lookup": sorted(lookup),
                "predictions": today,
                "new": added,
                "questions": queries,
            }
        )
    if blind:
        calls = [c for part in prefixes for c in part["calls"]]
    for i, label in enumerate(["input", "output"]):
        stats[label] = sum(c["usage"][i] for c in calls)
    stats["calls"] = len(calls)
    stats["unique"] = len(
        {
            x[:-2]
            for x in db.proof
            if x[0] in ("repeat", "contrast", "change", "variation")
        }
    )
    return {
        "stats": dict(stats),
        "days": daily,
        "proof": [[a, why] for a, why in db.proof.items()],
    }


def run():
    results = {name: replay(name) for name in GROUPS}
    results["blind"] = replay("typed", True)
    for name, x in results.items():
        print(name, x["stats"])
        for d in x["days"]:
            if d["predictions"] or d["new"]:
                print(d["day"], d["predictions"], d["new"])
    (OUT / "proofs.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf8"
    )
    return results


if __name__ == "__main__":
    run()
