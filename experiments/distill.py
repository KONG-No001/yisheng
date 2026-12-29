"""python experiments/distill.py E1  从一条事件及其近邻提炼新记忆。"""
import json
import sys
from links import expand
from events import root, ask, model
from sentence_transformers import SentenceTransformer

data = json.loads((root / "events-result.json").read_text(encoding="utf-8"))
events = data["events"]
seed = sys.argv[1] if len(sys.argv) > 1 else "E1"
local = root / ".bge-small-zh"
encoder = SentenceTransformer(str(local) if local.exists() else data["encoder"], device="cpu")

def encode(items):
    return encoder.encode(items, normalize_embeddings=True, show_progress_bar=False)

vectors = encode([e["summary"] for e in events])
i = next(i for i,e in enumerate(events) if e["id"] == seed)
scores = vectors @ vectors[i]
neighbors = [events[j] for j in scores.argsort()[::-1][:4]]
by_id = {e["id"]:e for e in neighbors}
rule = """从这些虚构的过往互动中提炼最多三条值得再次想起的新理解。只提炼跨事件才看得出的共同点、变化或差异，可包括不同人之间的共鸣和助手如何回应。每条保留具体情境、主体和转述来源。不能推断固定性格、当前意愿、人物关系或因果。避免重复，依据不足可返回空数组。每条至少引用两件事，每件给出一段逐字原话。返回 JSON {"memories":[{"text":"独立可读的自然语言记忆","evidence":[{"id":"事件编号","quote":"一段连续原话"}],"limit":"不能推出什么"}]}。"""
generated = ask(rule, json.dumps(neighbors, ensure_ascii=False))["memories"]
derived = []
for item in generated:
    refs = item["evidence"]
    if len({r["id"] for r in refs}) < 2 or not all(
        r["id"] in by_id and r["quote"].strip() and
        any(r["quote"] in line for line in by_id[r["id"]]["source"]) for r in refs
    ):
        print("引用校验未通过，跳过", item)
        continue
    derived.append(dict(id=f"{seed}_R{len(derived)+1}", kind="推断", text=item["text"],
                        evidence=refs, limit=item["limit"]))
queries = ["今天被工作耗空了。","我跟小林在工作累了之后有什么相似的地方？","我工作压力大的时候，每次都希望你帮我想办法吗？","周六拍鸟要带什么？"]
ids = [e["id"] for e in events + derived]
bank = encode([e["summary"] for e in events]+[m["text"] for m in derived])
rankings = []
for q,row in zip(queries, encode(queries) @ bank.T):
    ranking = {ids[j]:round(float(row[j]),4) for j in row.argsort()[::-1]}
    rankings.append(dict(query=q, ranking=ranking, linked=expand(ranking, derived)))
result = dict(model=model, encoder=data["encoder"], seed=seed, candidates=list(by_id),
              memories=derived, tests=rankings)
(root / f"derived-{seed}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(result,ensure_ascii=False))
