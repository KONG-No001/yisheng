"""Opt-in stage 9 retrieval. Legacy databases remain readable without migration."""

import re
from datetime import date
from functools import lru_cache

import numpy as np

from .engine import POLICY, Engine


def requested_month(day, query):
    """Return an explicit Chinese calendar month. Bare months mean the latest occurrence."""
    match = re.search(
        r"(?:(\d{4}年|今年|去年))?(?<!\d)(0?[1-9]|1[012])月(?!份?前)", query
    )
    if not match:
        return None
    now = date.fromisoformat(day)
    year, month = match.groups()
    month = int(month)
    if year and year[0].isdigit():
        y = int(year[:-1])
    else:
        y = now.year - int(year == "去年" or (not year and month > now.month))
    return f"{y:04}-{month:02}"


class WindowedEngine(Engine):
    """Keep the stage 8 writer, but bound working context and index event evidence."""

    policy = (
        POLICY
        + """
任务表是局部视图。新任务使用 next_task_id 起始的空闲编号。只在明确还需后续行动时创建任务，当轮已回答的闲聊和建议不建任务。早期原话优先于摘要。按月份查询时 history 表示当月记录，可能已被后续变更。first_message 仅表示首次发言。"""
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._extra = {}
        self._query = lru_cache(maxsize=8)(lambda text: self.encode([text])[0])

    def _scores(self, query, texts):
        missing = list(dict.fromkeys(t for t in texts if t not in self._extra))
        if missing:
            self._extra.update(zip(missing, self.encode(missing)))
        matrix = np.stack([self._extra[t] for t in texts])
        return np.einsum("ij,j->i", matrix, self._query(query))

    def recall(self, q, limit=4, *, month=None):
        if not self.nodes or limit <= 0:
            return []
        keys = [
            k for k, m in self.nodes.items() if not month or m["day"].startswith(month)
        ]
        if not keys:
            return []
        evidence = [self.nodes[k].get("evidence", "") for k in keys]
        summary = np.einsum(
            "ij,j->i", np.stack([self.vec[k] for k in keys]), self._query(q)
        )
        literal = [i for i, s in enumerate(evidence) if s and s not in self.data]
        if literal:
            scores = self._scores(q, [evidence[i] for i in literal])
            summary[literal] = scores if month else np.maximum(summary[literal], scores)
        ranked, seen = [], set()
        for i in np.argsort(-summary, kind="stable"):
            k = keys[i]
            while not month and self.nodes[k].get("next"):
                newer = self.nodes[k]["next"]
                k = newer
            m = self.nodes[k]
            identity = (m["n"], m.get("evidence", k))
            if m["status"] == "invalid" or identity in seen:
                continue
            seen.add(identity)
            ranked.append(k)
            if len(ranked) >= limit:
                break
        return ranked

    def find(self, day, user, arg):
        return self.recall(
            arg, 6, month=requested_month(day, arg) or requested_month(day, user)
        )

    def working(self, day, q, limit=4):
        """Select from known tasks without mutating, deleting or marking them complete."""
        tasks = {
            k: v for k, v in self.data.items() if k.startswith("T") and v["day"] <= day
        }
        if not tasks or limit <= 0:
            return {}
        # A saved card is authoritative even if the writer missed its status update.
        for k, task in tasks.items():
            receipt = self.data.get("C" + k)
            if (
                receipt
                and receipt["day"] <= day
                and receipt.get("ref") == task.get("ref")
                and task["status"] != "done"
            ):
                tasks[k] = dict(
                    task,
                    status="done",
                    done="摘录卡已保存",
                    todo="",
                    day=receipt["day"],
                )
        keys = sorted(tasks, key=lambda k: tasks[k]["day"], reverse=True)
        recent = [
            k
            for k in keys
            if (date.fromisoformat(day) - date.fromisoformat(tasks[k]["day"])).days <= 7
        ]
        explicit = re.findall(r"(?<![a-zA-Z0-9])T[0-9]+(?![a-zA-Z0-9])", q)
        chosen = [k for k in explicit if k in tasks]
        scores = self._scores(
            q, [str(tasks[k]["goal"]) + " " + str(tasks[k]["todo"]) for k in keys]
        )
        ranked = [keys[i] for i in np.argsort(-scores, kind="stable")]
        if re.search("继续|上次|接着|回来|暂停|没做完|摘录卡", q):
            chosen.extend(
                [
                    k
                    for k in ranked
                    if tasks[k]["status"] != "done" and tasks[k].get("ref")
                ][:1]
            )
        chosen.extend([k for k in recent if tasks[k]["status"] == "active"][:1])
        chosen.extend(
            keys[i] for i in np.argsort(-scores, kind="stable") if scores[i] >= 0.55
        )
        if re.search("完成|做完|刚才", q):
            chosen = (
                chosen[:1]
                + [k for k in recent if tasks[k]["status"] == "done"][:1]
                + chosen[1:]
            )
        return {k: tasks[k].copy() for k in list(dict.fromkeys(chosen))[:limit]}

    def context(self, day, q):
        month = requested_month(day, q)
        if month:
            ids = self.recall(q, month=month)
            ctx = {
                "today": day,
                "history": self._history(ids),
                "user": q,
                "work": self.working(day, q),
            }
        else:
            ctx = super().context(day, q)
        return self._task_context(day, q, ctx)

    def _task_context(self, day, q, ctx):
        ctx["next_task_id"] = "T" + str(
            max([int(k[1:]) for k in self.data if re.fullmatch("T[0-9]+", k)] or [0])
            + 1
        )
        if re.search(
            r"第一(?:次|句|回).{0,6}(?:跟你|和你|见面|说了什么|消息)|最初.{0,3}(?:和你|跟你)|第一条消息",
            q,
        ):
            row = self.db.execute(
                "SELECT day,user FROM runs WHERE n=1 AND day<=?", (day,)
            ).fetchone()
            if row:
                ctx["first_message"] = {"day": row[0], "quote": row[1]}
        return ctx
