"""读取已完成模拟，对选定日期做独立对照，不将对照回复写回记忆。"""
import json
from events import root
from month import respond,call
from concurrent.futures import ThreadPoolExecutor
rows=json.loads((root/"month-result.json").read_text(encoding="utf-8"))
assert len(rows)==30
def probe(n):
    row=rows[n-1]
    events={t["id"]:t["event"] for t in rows[:n-1]}
    ctx=dict(day=row["id"],user=row["user"])
    a=call(respond,dict(ctx,history=[]))
    b=call(respond,dict(ctx,history=[events[k] for k in row["candidates"] if k in events]))
    return dict(day=row["id"],no_memory=a,events_only=b)
with ThreadPoolExecutor(3) as pool:
    controls=list(pool.map(probe,[14,23,26,28,29,30]))
(root/"month-controls.json").write_text(json.dumps(controls,ensure_ascii=False,indent=2),encoding="utf-8")
for t in controls: print(t["day"],t["no_memory"]["reply"],t["events_only"]["reply"])
