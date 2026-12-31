import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from bench import HERE, Q, chat, save

PROMPT = "你回答同一用户关于过去30天的问题。只依据给出的候选记忆，可能有无关或相互冲突内容。分清用户和其他人、旧状态和新状态。证据不够如实说不清楚，不要补猜。用一两句简短中文，直接回答。"


def ask(pair):
    name, q = pair
    t = time.perf_counter()
    answer, usage = chat(
        "qa" + name,
        PROMPT,
        json.dumps({"问题": q["q"], "候选记忆": q["context"]}, ensure_ascii=False),
    )
    return {
        "q": q["q"],
        "answer": answer,
        "usage": usage,
        "seconds": round(time.perf_counter() - t, 3),
    }


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=4) as pool:
        for name in sys.argv[1:]:
            d = json.loads((HERE / (name + ".json")).read_text(encoding="utf8"))
            print(name, len(d["writes"]), len(d["queries"]), flush=True)
            assert len(d["writes"]) == 30 and [q["q"] for q in d["queries"]] == Q
            save(name + "_qa", list(pool.map(ask, [(name, q) for q in d["queries"]])))
