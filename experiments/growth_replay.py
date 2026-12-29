"""冻结月底前的两份网络，试验沿证据反查。"""
from grow import Network, root, json, call, READ
from sentence_transformers import SentenceTransformer
local=root/".bge-small-zh"
encoder=SentenceTransformer(str(local) if local.exists() else "BAAI/bge-small-zh-v1.5",device="cpu")
out=[]
for name in ("growth-before-guard","growth"):
    rows=json.loads((root/(name+".json")).read_text(encoding="utf8"))
    net=Network(lambda x:encoder.encode(x,normalize_embeddings=True,show_progress_bar=False))
    for t in rows[:29]: net.commit(t)
    last=rows[29]
    q=last["added"][0]["quote"]
    normal,_=net.recall(q)
    assert normal["expanded"]==last["expanded"]
    trace,history=net.recall(q,reverse=True)
    assert set(trace["expanded"])<=net.active
    reply=call(READ,dict(day="D30",user=q,history=history))
    out.append(dict(snapshot=name,user=q,before=last["prediction"],additional=sorted(set(trace["expanded"])-set(normal["expanded"])),after=reply))
    print(out[-1])
(root/"growth-replay.json").write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf8")
