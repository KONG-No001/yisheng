"""Read-only hybrid retrieval over a snapshot of an ExperienceEngine."""

import math
import re
from collections import Counter, defaultdict
from datetime import date

import numpy as np


def tokens(text):
    for part in re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+", text.lower()):
        if part.isascii() or len(part) == 1:
            yield part
        else:
            yield from (part[i : i + 2] for i in range(len(part) - 1))


def window(query, year):
    """Explicit Chinese calendar date/month. The caller supplies the reference year."""
    m = re.search(r"(?<!\d)(?:(\d{4})年)?(\d{1,2})月(?:(\d{1,2})[日号])?", query)
    if not m:
        return None
    y, month, day = m.groups()
    if not y and year is None:
        return None
    d = date(int(y or year), int(month), int(day or 1))
    return d.isoformat() if day else d.isoformat()[:7]


def fuse(*lists):
    scores = Counter()
    for keys in lists:
        for i, k in enumerate(keys, 1):
            scores[k] += 1 / (60 + i)
    return sorted(scores, key=scores.get, reverse=True)


class HybridIndex:
    """Rebuild after writes. Only timeline() emits superseded text as dated history."""

    def __init__(self, engine, *, facts_only=False):
        self.engine = engine
        self.turn = engine.n
        self.keys = [
            k
            for k in engine.vec
            if not facts_only or "refs" not in engine.nodes[k] or k.startswith("E")
        ]
        self.matrix = (
            np.stack([engine.vec[k] for k in self.keys]) if self.keys else None
        )
        self.edges = defaultdict(set)
        self.source = {}
        self.postings = defaultdict(list)
        self.dates = defaultdict(list)
        lengths = {}
        for k in self.keys:
            node = engine.nodes[k]
            refs = node.get("refs", [])
            if node.get("kind") == "experience" and node["status"] != "invalid":
                self.source.update(dict.fromkeys(refs, k))
            for ref in [*refs, node.get("prev")]:
                if ref:
                    self.edges[k].add(ref)
                    self.edges[ref].add(k)
            freq = Counter(tokens(node["text"]))
            lengths[k] = sum(freq.values())
            for word, count in freq.items():
                self.postings[word].append((k, count))
        avg = sum(lengths.values()) / max(len(lengths), 1) or 1
        for word, posting in self.postings.items():
            idf = math.log((len(self.keys) + 1) / (len(posting) + 0.5))
            self.postings[word] = [
                (k, idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * lengths[k] / avg)))
                for k, tf in posting
            ]
        self.canonical = {}
        for key in self.keys:
            k = key
            while engine.nodes[k].get("next"):
                k = engine.nodes[k]["next"]
            if engine.nodes[k]["status"] == "invalid":
                continue
            self.canonical[key] = self.source.get(k, k)
        for k in dict.fromkeys(self.canonical.values()):
            day = engine.nodes[k]["day"]
            self.dates[day].append(k)
            self.dates[day[:7]].append(k)

        # Explicit history can point to a retired episode. Render it only
        # through timeline(), which reserves space for the replacement first.
        self.historical = self.canonical.copy()
        self.history_dates = defaultdict(list)
        for k in self.keys:
            node = engine.nodes[k]
            if (
                node.get("kind") == "experience"
                and node["status"] == "invalid"
                and any(engine.nodes[r].get("next") for r in node["refs"])
            ):
                self.historical[k] = k
                self.historical.update(dict.fromkeys(node["refs"], k))
        for k in dict.fromkeys(self.historical.values()):
            day = engine.nodes[k]["day"]
            self.history_dates[day].append(k)
            self.history_dates[day[:7]].append(k)

    def paths(self, query, year=None, *, history=True):
        if self.engine.n != self.turn:
            raise RuntimeError("Rebuild HybridIndex after observe()")
        scope = window(query, year)
        if self.matrix is None:
            return {"S": [], "K": [], "G": [], "T": [], "scope": scope}
        vec = self.engine.encode([query])[0]
        sem = [self.keys[i] for i in np.argsort(-(self.matrix @ vec), kind="stable")]
        scores = Counter()
        for word in sorted(set(tokens(query))):
            for k, score in self.postings.get(word, ()):
                scores[k] += score
        kw = sorted(scores, key=scores.get, reverse=True)
        # Traverse one hop in the stored evidence and replacement graph.
        graph = Counter()
        for rank, seed in enumerate(fuse(sem[:40], kw[:40])[:40], 1):
            for neighbor in sorted(self.edges.get(seed, ())):
                graph[neighbor] += 1 / (60 + rank)
        mapping = self.historical if history and scope else self.canonical
        dates = self.history_dates if history and scope else self.dates

        def distinct(keys):
            return list(dict.fromkeys(mapping[k] for k in keys if k in mapping))

        return {
            "S": distinct(sem),
            "K": distinct(kw),
            "G": distinct(sorted(graph, key=graph.get, reverse=True)),
            "T": dates.get(scope, []),
            "scope": scope,
        }

    @staticmethod
    def rank(paths, arms="SKGT", limit=4, strict=True):
        if limit < 1:
            return []
        scoped = "T" in arms and paths["scope"] is not None and strict
        allowed = set(paths["T"])
        lists = []
        for arm in arms:
            if scoped and arm == "T" and len(arms) > 1:
                continue
            seq = paths[arm]
            if scoped:
                seq = [k for k in seq if k in allowed]
            lists.append(seq[:64])
        return fuse(*lists)[:limit]

    def recall(self, query, year=None, limit=4):
        paths = self.paths(query, year)
        return self.engine.timeline(self.rank(paths, limit=limit), limit)
