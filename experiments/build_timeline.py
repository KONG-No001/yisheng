"""从月末已有用户原话构建时间线，独立于测试问题。"""
import json
from events import root,ask
rows=json.loads((root/"month-result.json").read_text(encoding="utf8"))
quotes={r["id"]:r["user"] for r in rows}
prompt="""只根据按日排列的用户原话，把跨天的同一件事或同一主体同一方面的变化整理成多条时间线。不要编造身份、日期、因果或用户没有确认的结果。区分一次性状态、计划、事实变化、澄清。对每条线给简短主题，每个节点用原始日编号，按记录日递增。可以把同一事件归入不同主题。保留起点、中间变化和最新记录，尤其注意不同主体之间的互动、意愿和知情情况。独立琐事可以省略。仅返回 JSON {"threads":[{"topic":"主体及方面","days":["D01","D05"]}]}，不要写任何答案或总结。"""
threads=ask(prompt,json.dumps(quotes,ensure_ascii=False))["threads"]
for t in threads:
    t["days"]=sorted(set(t["days"]) & quotes.keys())
threads=[t for t in threads if len(t["days"])>=2]
(root/"timeline.json").write_text(json.dumps(threads,ensure_ascii=False,indent=2),encoding="utf8")
print(threads)
