"""Read-only replay on the same post-month graph and the same ranked hits."""

import json
from concurrent.futures import ThreadPoolExecutor

from .run import HERE, ExperienceEngine, ask, save


def replay():
    nodes = json.loads((HERE / "experience_store.json").read_text(encoding="utf8"))[
        "nodes"
    ]
    rows = json.loads((HERE / "experience.json").read_text(encoding="utf8"))
    with ExperienceEngine(":memory:", None, None, None) as engine:
        engine.nodes = nodes
        for row in rows:
            quotes = engine.timeline(row["ids"])
            row["base_ids"] = row["ids"]
            row["ids"] = list(quotes)
            row["context"] = "\n".join(quotes.values())[:900]
            row.pop("seconds")
            row.pop("qa")
        with ThreadPoolExecutor(max_workers=4) as pool:
            for row, answer in zip(
                rows, pool.map(ask, [("timeline", r) for r in rows]), strict=True
            ):
                row["qa"] = answer
        save("timeline", rows)


if __name__ == "__main__":
    replay()
