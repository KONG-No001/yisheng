"""python stage4.py   复用第三阶段写入和向量命中，重跑三组 READ。"""
import json
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from grow import READ, root, model
from events import client

HOT, WARM = 7, 14
GATE = .50
groups = ["原网络", "仅窗口", "窗口＋唤醒", "原话唤醒"]


def dump(obj):
    return json.dumps(obj, ensure_ascii=False)


class Window:
    def __init__(self):
        self.nodes, self.archive, self.notes, self.latest = {}, {}, {}, {}
        self.active = set()

    def commit(self, row):
        for node in row["added"]:
            self.nodes[node["id"]] = node
        for a, rel, b in row["edges"]:
            if rel == "澄清":
                self.notes.setdefault(b, []).append(a)
        self.active = set(row["active"])
        self.latest = row["states"]
        # 当天结束时只保留最近七天的完整事件。原话和回复无损归档。
        for k, n in list(self.nodes.items()):
            if k.startswith("D") and int(row["day"][1:]) - int(k[1:]) >= HOT and k not in self.archive:
                self.archive[k] = zlib.compress(dump(n).encode())
                self.nodes[k] = dict(id=k, text=n["text"])

    def full(self, k):
        return json.loads(zlib.decompress(self.archive[k])) if k in self.archive else self.nodes[k]

    def age(self, row, key):
        return int(row["day"][1:]) - int(key[1:])

    def recall(self, row, wake, evidence=False, reserve=False):
        seeds = row["seeds"]
        days = {k for k in row["expanded"] if k.startswith("D") and self.age(row, k) <= WARM}
        ideas = {k for k in seeds if k.startswith("R") and self.age(row, k) <= WARM}
        routes = {}
        if wake:
            for k, score in seeds.items():
                if score < GATE:
                    continue
                if k.startswith("R"):
                    ideas.add(k)
                for d in self.nodes[k].get("sources", [k]):
                    if d in self.archive:
                        routes.setdefault(d, []).append(k)
            # 从直接命中的事件沿当天仍有效的归纳回查一跳，最多补两条旧原话。
            extra = 0
            for d in seeds:
                if not d.startswith("D"):
                    continue
                r = "R"+d[1:]
                if r not in self.active or d not in self.nodes[r]["sources"]:
                    continue
                for old in self.nodes[r]["sources"]:
                    if old in self.archive and old not in routes and extra < 2:
                        routes[old] = [d+"→"+r]
                        extra += 1
            days.update(routes)
        if evidence:
            # 归纳只作索引。先取命中归纳的来源，再取直接命中和有语义支持的反查。
            candidates = {}
            if reserve:
                for k, score in seeds.items():
                    if k.startswith("D") and score >= GATE and k in self.archive:
                        candidates[k] = [k]
                        break
            for k in seeds:
                if k.startswith("R") and (k in ideas or seeds[k] >= GATE):
                    for d in self.nodes[k]["sources"]:
                        if d in self.archive:
                            candidates[d] = [k]
            for d, via in routes.items():
                if any("→" not in v for v in via) or max(seeds.values()) >= GATE:
                    candidates.setdefault(d, via)
            days.difference_update(d for d in routes if self.age(row, d) > WARM)
            routes = dict(list(candidates.items())[:3])
            days.update(routes)
            ideas.clear()
        refs = days | {d for k in ideas for d in self.nodes[k]["sources"]}
        notes = {n for d in refs for n in self.notes.get(d, [])}
        states = {self.latest[n["key"]] for n in self.nodes.values()
                  if "key" in n and n["day"] in refs}
        ids = sorted(days)+sorted(ideas)+sorted(notes)+sorted(states)
        assert set(ids) <= self.active
        history = []
        for k in ids:
            if k in routes:
                original = self.full(k)
                history.append(dict(id=k, quote=original["quote"]) if evidence else original)
            else:
                history.append(self.nodes[k])
        return history, routes


def replay():
    net = Window()
    rows = json.loads((root/"growth.json").read_text(encoding="utf8"))
    pairs = json.loads((root/"month-result.json").read_text(encoding="utf8"))
    assert len(rows) == len(pairs) == 30
    records = []
    for i, (row, pair) in enumerate(zip(rows, pairs), 1):
        day = row["day"]
        event = row["added"][0]
        assert day == pair["id"] == f"D{i:02}" and (event["quote"],event["reply"]) == (pair["user"],pair["reply"])
        assert set(row["expanded"]) <= net.active and set(row["seeds"]) <= net.active
        base = [net.full(k) for k in row["expanded"]]
        for label, (history, routes) in zip(groups, [(base, {}), net.recall(row, False), net.recall(row, True), net.recall(row, True, True)]):
            records.append(dict(day=day, group=label, user=pair["user"], seeds=row["seeds"],
                                routes=routes, history=history, chars=len(dump(history))))
        net.commit(row)
        assert len(net.archive) == max(0, i-HOT)
    assert all(net.full(r["day"]) == r["added"][0] for r in rows)
    folder = root/"stage4-archive"
    folder.mkdir(exist_ok=True)
    for k, data in net.archive.items():
        (folder/(k+".zlib")).write_bytes(data)
    (folder/"index.json").write_text(dump(dict(nodes=net.nodes, active=sorted(net.active),
        notes=net.notes, latest=net.latest)), encoding="utf8")
    return records


def predict(rec):
    payload = {k:rec[k] for k in ("day","user","history")}
    result = client.with_options(timeout=45, max_retries=1).chat.completions.create(
        model=model, messages=[dict(role="system",content=READ+" 仅输出 JSON。"),
        dict(role="user",content=dump(payload))], temperature=0,
        response_format={"type":"json_object"},extra_body={"thinking":{"type":"disabled"}})
    answer = json.loads(result.choices[0].message.content)
    return dict(reply=answer["reply"], used=answer.get("used",[]), model=result.model,
                tokens=result.usage.prompt_tokens, output=result.usage.completion_tokens)


if __name__ == "__main__":
    records = replay()
    path = root/"stage4-results.json"
    saved = json.loads(path.read_text(encoding="utf8")) if path.exists() else []
    cache = {(r["day"],r["group"]):r for r in saved}
    with ThreadPoolExecutor(4) as pool:
        jobs = {}
        for i, rec in enumerate(records):
            prev = cache.get((rec["day"],rec["group"]), {})
            if "reply" in prev and all(prev[k]==v for k,v in rec.items()):
                records[i] = prev
            else:
                jobs[pool.submit(predict, rec)] = rec
        for job in as_completed(jobs):
            rec = jobs[job]
            try:
                rec.update(job.result())
            except Exception as e:
                print(rec["day"], type(e).__name__, getattr(e,"status_code",None),flush=True)
                continue
            path.write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding="utf8")
            print(rec["day"],rec["group"],rec["tokens"],flush=True)
    assert all("reply" in r for r in records)
