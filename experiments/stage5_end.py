"""python stage5_end.py  Additional year-end probes on frozen memory."""
import torch
from sentence_transformers import SentenceTransformer
from stage5 import Year, read, save, root, predict, out, ThreadPoolExecutor, as_completed


def run():
    net=Year()
    rows=read("events.json")
    for row in rows:
        net.expire(row["day"])
        net.apply(row)
    tests=[]
    for q in read("queries.json"):
        kind=q["kind"]
        month=q["month"]
        if kind=="纠错":
            project=q["user"].split("项目")[0]
            text=f"之前说{project}项目人手不够，后来查明延误的真正原因是什么？"
        elif kind=="当月":
            text=q["user"].split("读书会")[0]+"那场读书活动，我带回家的奖品叫什么？"
        elif kind in ("小林","小琳"):
            text=f"只回忆今年{month}月公布的排班表，{kind}当月上什么班？只说当月班次。"
        else:continue
        tests.append(dict(user=text,month=month,kind=kind,pattern=q["pattern"]))
    for q in read("queries.json"):
        if q["kind"]=="纠错":
            tests.append(dict(user=q["user"],month=q["month"],kind="原问",pattern=q["pattern"]))
    torch.set_num_threads(4)
    encoder=SentenceTransformer(str(root/".bge-small-zh") if (root/".bge-small-zh").exists() else "BAAI/bge-small-zh-v1.5",device="cpu")
    keys=[k for k in net.nodes if k.startswith(("D","R"))]
    text=[net.nodes[k]["text"] for k in keys]+[q["user"] for q in tests]
    v=encoder.encode(text,normalize_embeddings=True,batch_size=64,show_progress_bar=False)
    scores=v[len(keys):]@v[:len(keys)].T
    saved=read("end.json") if (out/"end.json").exists() else {}
    with ThreadPoolExecutor(5) as pool:
        jobs={}
        for i,test in enumerate(tests):
            test.update(net.query(365,scores[i],keys))
            test["history"]=[dict(n,record_day=net.dates[n["id"]]) for n in test["history"]]
            if saved.get(str(i),{}).get("case")!=test:
                jobs[pool.submit(predict,dict(day="D365",**test))]=str(i)
        for job in as_completed(jobs):
            k=jobs[job]
            saved[k]=dict(case=tests[int(k)],**job.result())
            save("end.json",saved)
    assert len(saved)==55
    print("year-end complete")

if __name__=="__main__":run()

