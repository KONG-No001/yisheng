"""Offline evidence check, no new model calls."""
from stage5 import Year,read,save,predict,out
import sys

def coverage():
    net=Year()
    cases=read("queries.json")
    results=[]
    retry=[]
    rows=read("events.json")
    for i,row in enumerate(rows):
        net.expire(row["day"])
        net.apply(row)
        if i+1<len(rows) and rows[i+1]["day"]==row["day"]:continue
        for c in cases:
            if c["day"]!=row["day"] or not c["targets"]:continue
            seed=c["seeds"]
            days=set()
            for k in seed:days.update(net.nodes[k].get("sources",[k]))
            for d in list(days):
                for t in net.full(d)["topics"]:days.update(net.topics[t])
            data=dict(day=row["day"],expanded=days,seeds=seed)
            before,old=net.recall(data,True,True)
            after,new=net.recall(data,True,True,reserve=True)
            def supported(history):
                ids={n["id"] for n in history}
                if c["kind"]=="顺序" and "S08_1" in ids:ids.add("D08")
                if c["kind"]=="纠错":ids.update("D"+k[1:] for k in list(ids) if k.startswith("C"))
                if c["kind"]=="澄清" and "C20" in ids:ids.add("D20")
                return set(c["targets"])<=ids
            assert before==c["history"]
            if before!=after:
                retry.append(dict(month=c["month"],kind=c["kind"],user=c["user"],day="D%03d"%c["day"],history=after,pattern=c["pattern"]))
            results.append(dict(month=c["month"],kind=c["kind"],before=supported(before),after=supported(after),old=old,new=new))
    assert len(results)==103
    save("coverage.json",results)
    print("different inputs",len(retry))
    if "--answers" in sys.argv:
        saved=read("reserve.json") if (out/"reserve.json").exists() else {}
        for i,case in enumerate(retry):
            if saved.get(str(i),{}).get("case")!=case:
                saved[str(i)]=dict(case=case,**predict(case))
                save("reserve.json",saved)
    print(sum(t["before"] for t in results),sum(t["after"] for t in results))
    print([(x["month"],x["kind"]) for x in results if not x["after"]])
if __name__=="__main__":coverage()
