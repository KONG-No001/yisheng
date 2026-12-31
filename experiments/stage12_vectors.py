"""Save cosine values for an offline, prefix-restricted replay."""

import json
import os
from pathlib import Path

if __package__:
    from .stage12_extract import OUT, days, prefix, valid
else:
    from stage12_extract import OUT, days, prefix, valid


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def atoms(row, part="full"):
    return row[part][-1]["response"]["atoms"]


def load():
    steps = read(OUT / "days.json")["steps"]
    assert len(steps) == 30 and [s["text"] for s in steps] == days()
    for s in steps:
        for p, q in (("full", s["text"]), ("prefix", prefix(s["text"]))):
            assert valid(s[p][-1]["response"], q)
    return steps


def run():
    from sentence_transformers import SentenceTransformer

    path = Path(
        os.getenv(
            "YISHENG_BGE",
            Path(__file__).resolve().parents[2] / "memory-demo" / ".bge-small-zh",
        )
    )
    model = SentenceTransformer(
        str(path) if path.is_dir() else "BAAI/bge-small-zh-v1.5", device="cpu"
    )
    terms = sorted(
        {x[2] for s in load() for p in ["prefix", "full"] for x in atoms(s, p)}
    )
    vectors = model.encode(terms, normalize_embeddings=True, show_progress_bar=False)
    scores = vectors @ vectors.T
    payload = {
        "dimensions": vectors.shape[1],
        "terms": terms,
        "cosine": [[round(float(v), 6) for v in row] for row in scores],
    }
    (OUT / "cosine.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf8"
    )
    print(len(terms), vectors.shape)


if __name__ == "__main__":
    run()
