"""Blind suffix check. Extract context only from the first clause of each day."""

import json
import re
from concurrent.futures import ThreadPoolExecutor

if __package__:
    from .stage11_formal import OUT, TYPED, days, request, validate
else:
    from stage11_formal import OUT, TYPED, days, request, validate


def prefix(text):
    return re.split(r"[，。？！；、]", text, maxsplit=1)[0]


def run(client, model):
    steps = json.loads((OUT / "typed.json").read_text(encoding="utf8"))["steps"]
    texts = days()

    def extract(i):
        fragment = prefix(texts[i])
        vocab = sorted(
            {
                tuple(r[1:4])
                for s in steps[:i]
                for r in s["calls"][-1]["response"].get("facts", [])
            }
        )
        ctx = {"历史原话": texts[:i], "已用类别属性值": vocab, "今天原话": fragment}
        attempts = []
        for _ in range(4):
            r = request(
                client,
                model,
                TYPED
                + "本次只提取 C 类背景。只能输出六列数组，第二列严格填 C，末列只能引用今天原话，queries 为空。",
                ctx,
            )
            attempts.append(r)
            try:
                validate(r["response"], fragment)
                return {"prefix": fragment, "calls": attempts}
            except ValueError as e:
                ctx["错误"] = str(e)
        raise ValueError(i)

    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(extract, range(len(texts))))
    (OUT / "blind.json").write_text(
        json.dumps({"model": model, "steps": rows}, ensure_ascii=False, indent=2),
        encoding="utf8",
    )


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
