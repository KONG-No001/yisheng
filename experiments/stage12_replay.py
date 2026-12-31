"""Controlled propagation test. The scoring labels are kept outside replay."""

import re

from yisheng.provenance import Ledger

if __package__:
    from .stage12_lineage import BASE, OUT, TRACE, load, read, replay, schedule
    from .stage12_vectors import atoms
else:
    from stage12_lineage import BASE, OUT, TRACE, load, read, replay, schedule
    from stage12_vectors import atoms

MODES = ("trust", "isolate", "initial", "dual", "guard", "legacy")
FUTURE = re.compile("此后|余下|后来|晚些|未来|下次|以后")


def materialize(mode):
    if mode not in MODES:
        raise ValueError(mode)
    ledger = Ledger()
    g = replay("D", read(BASE / "links.json"), read(BASE / "reverse.json"))
    data = read(TRACE)
    plan = schedule()
    dual = read(OUT / "dual.json")
    isolated = read(OUT / "isolated.json")
    visible_at_birth = mode in ("trust", "legacy")
    for day, (row, s, alt) in enumerate(
        zip(load(), data["steps"], dual, strict=True), 1
    ):
        assert s["text"] == row["text"] and alt["day"] == day
        raw = f"d{day}"
        ledger.observe(raw, day, s["text"])
        for i, atom in enumerate(atoms(row)):
            ledger.derive(f"{day}f{i}", day, atom[2], [raw], "atom")
        for pair, why in g["edges"].items():
            if pair.split("-")[1].startswith(f"{day}f"):
                ledger.derive(pair, day, why, pair.split("-"), "link")
        assert s["new"] == {k: c for k, (d, c) in plan.items() if d == day}
        for k, claim in s["new"].items():
            parents = [raw]
            if k.startswith("D"):
                parents = [*k[1:].split("-"), g["proposals"][k[1:]]["依据"]]
            ledger.derive(k, day, claim, parents, legacy=visible_at_birth)
            previous = k
            for i, r in enumerate(s["echoes"][k], 1):
                key = f"{k}.{i}"
                ledger.derive(
                    key,
                    day,
                    r["response"]["text"],
                    [previous],
                    "echo",
                    visible_at_birth,
                )
                if mode not in ("trust", "isolate"):
                    ledger.review(k, key, ledger.nodes[key].text, "支持", True)
                previous = key
        if mode in ("trust", "isolate"):
            continue
        checks = dict(s["checks"])
        if mode != "initial":
            checks.update(alt["extra"])
        for k, r in checks.items():
            proposed = r["judge"]["response"]
            decision = proposed["verdict"]
            verification = r.get("verify", {}).get("response", {})
            ok = verification.get("ok") is True
            revision = (
                proposed["revision"] if verification.get("replacement") is True else ""
            )
            gate = ""
            if ok and mode in ("guard", "legacy"):
                if day <= ledger.nodes[k].day and FUTURE.search(ledger.nodes[k].text):
                    ok = False
                    gate = "预测区间未开始"
                elif isolated[f"{day}/{k}"]["response"]["test"] != decision:
                    ok = False
                    gate = "单独核对不一致"
                elif decision == "反驳" and not revision.strip():
                    revision = proposed["quote"]
                    gate = "仅保留反证原句"
            event = ledger.review(k, raw, proposed["quote"], decision, ok, revision)
            event["gate"] = gate
    return ledger
