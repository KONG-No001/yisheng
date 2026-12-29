"""Offline export and integrity audit, including partial snapshots during replay."""
import json,sqlite3,zlib
from collections import Counter
from statistics import mean
from stage8 import ROOT,OUT,read,js

def pretty(p,x):
    p.write_text(json.dumps(x,indent=1,ensure_ascii=False),encoding="utf8")

def extract():
    db=sqlite3.connect(f"file:{(OUT/'year.db').as_posix()}?mode=ro",uri=True)
    db.execute("begin")
    assert db.execute("PRAGMA quick_check").fetchone()[0]=="ok"
    nodes={}; data={}; rows=[]; bad=[]; edges=[]; reviews=[]; costs=[]
    inputs=read(OUT/"inputs.json")
    for n,day,user,answer,blob in db.execute("select * from runs order by n"):
        assert n==len(rows)+1 and [day,user]==inputs[n-1]
        t=json.loads(zlib.decompress(blob))
        ctx=t["context"]
        assert ctx["today"]==day and ctx["user"]==user
        # Replay each incremental change, including tool evidence and working state.
        for k,node in ctx["history"].items():
            assert nodes[k]==node and node["n"]<n and node["day"]<=day
        assert all(data[k]==v for k,v in ctx["work"].items())
        if n==1:assert not ctx["work"] and not ctx["history"]
        ops=Counter()
        raw=t["calls"][-1]["output"]
        assert raw["a"]==answer
        for call in t["calls"]:costs.append(call["usage"])
        if "review" in t:
            reviews.append(n);costs.append(t["review"]["usage"])
        for phase in ["turn","review"]:
            if phase=="review" and phase not in t:continue
            d=t["delta"] if phase=="turn" else t["review"]["delta"]
            for op,item,why in d["errors"]:
                bad.append(dict(n=n,phase=phase,op=op,proposal=item,error=why))
            for k,v in d["nodes"].items():
                if k not in nodes:
                    assert v["n"]==n and v["day"]==day
                    if "refs" in v:
                        assert len({nodes[src]["n"] for src in v["refs"]})>=2
                        ops["归纳"]+=1
                        edges.extend([[k,"归纳自",src] for src in v["refs"]])
                    else:
                        ev=v["evidence"]
                        assert ev in user or ev in d["data"] or ev in data
                        ops["事件"]+=1
                        if v.get("prev"):
                            ops["替代"]+=1
                            edges.append([k,"替代",v["prev"]])
                elif nodes[k]["status"]!=v["status"]:
                    ops[{"active":"唤醒","cold":"沉睡","invalid":"失效","superseded":"被替代"}[v["status"]]]+=1
                nodes[k]=v
            data.update(d["data"])
        pending=sum(k.startswith("T") and v["status"]!="done" for k,v in data.items())
        rows.append(dict(n=n,day=day,user=user,answer=answer,ops=dict(ops),nodes=len(nodes),
             hot=sum(x["status"]=="active" for x in nodes.values()),pending=pending,
             input=t["calls"][0]["usage"][0],ms=t["ms"],work_chars=len(js(ctx["work"])),
             recall_chars=len(js(ctx["history"])),tools=[i[0] for i in ctx.get("tools",[])],
             errors=len(t["delta"]["errors"])))
    assert nodes=={k:json.loads(b) for k,b in db.execute("select id,body from nodes")}
    assert data=={k:json.loads(b) for k,b in db.execute("select id,body from data")}
    vecbytes=db.execute("select sum(length(vec)) from nodes").fetchone()[0]
    db.close()
    for k,v in nodes.items():
        if "next" in v:assert nodes[v["next"]]["prev"]==k
        if v["status"]!="invalid":
            assert all(nodes[i]["status"] in ["active","cold"] for i in v.get("refs",[]))
    for k,v in data.items():
        if k.startswith("C"):
            assert v["front"]==data[v["ref"]]["quote"] and v["back"]==data[v["ref"]]["source"]
    return rows,nodes,data,bad,edges,costs,vecbytes

def stats(rows,nodes,data,bad,edges,costs,vecbytes):
    operations=Counter()
    for r in rows:operations.update(r["ops"])
    return dict(turns=len(rows),days=len(set(r["day"] for r in rows)),last=rows[-1]["day"],
        calls=len(costs),input=sum(x[0] for x in costs),output=sum(x[1] for x in costs),
        elapsed_s=round(sum(r["ms"] for r in rows)/1000,1),operations=dict(operations),
        status=dict(Counter(n["status"] for n in nodes.values())),nodes=len(nodes),edges=len(edges),
        work=dict(Counter(x["status"] for k,x in data.items() if k.startswith("T"))),
        tool_data=dict(Counter(k[0] for k in data)),rejected=dict(Counter(b["op"] for b in bad)),
        vectors=vecbytes,empty=sum(not r["ops"].get("事件") for r in rows))

def export():
    all_data=extract()
    s=stats(*all_data)
    print(s)
    if s["turns"]==1000:
        for filename,items in zip(["turns","nodes","work-and-tools","rejected","edges"],all_data):
            pretty(OUT/(filename+".json"),items)
        pretty(OUT/"stats.json",s)
    return all_data

if __name__=="__main__":export()
