"""只回放关键日期。沿入选理解的来源补齐原始经历，不影响主实验。"""
from month import root,call,respond,json
rows=json.loads((root/"month-result.json").read_text(encoding="utf-8"))
replay=[]
for n in [23,28,30]:
    row=rows[n-1]
    bank={m["id"]:m for t in rows[:n-1] for m in [t["event"],*t["new"]]}
    ids=row["candidates"]
    extra=list(dict.fromkeys(k for i in ids for k in bank[i].get("sources",[]) if k not in ids))
    r=call(respond,dict(day=row["id"],user=row["user"],history=[bank[k] for k in ids+extra]))
    replay.append(dict(day=row["id"],extra=extra,reply=r["reply"],used=r["used"]))
    print(replay[-1])
(root/"month-replay.json").write_text(json.dumps(replay,ensure_ascii=False,indent=2),encoding="utf-8")
