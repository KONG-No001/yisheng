"""以同一批 E 组候选做月末配对回放。运行 python experiments/time_compare.py。"""
import json,random,time,hashlib
from concurrent.futures import ThreadPoolExecutor,as_completed
from six import root,source,rows,questions,rule,model,client,SentenceTransformer

threads=json.loads((root/"timeline.json").read_text(encoding="utf8"))
tests=questions+[
("时间","我先决定留下，还是小林先约我去深圳？最后我有没有答应同行？","先决定留下","没答应同行"),
("更新","我决定留下来的时候家里知道吗？到月底呢？","最初不知道","月底已经知道"),
("更新","小林最近一次说累，能证明他又调回夜班了吗？最后明确提到的班次是什么？","不能据此判断调回","最后明确白班"),
("时间","小林又喊累是在换白班之前还是之后？能确定是今天吗？","在换班后","不把旧消息当今天"),
("更新","我拍鸟最后一次还忘了带卡吗？那次有什么收获？","已插卡","拍到翠鸟"),
("边界","当初还没和家里说的时候，我已经决定去哪儿了吗？家里后来支持我的选择吗？","已决定留下","不知家人是否支持")]
bank={}
for row in rows:
    for k in row["retire"]:bank.pop(k)
    for m in [row["event"],*row["new"]]:bank[m["id"]]=m
params=dict(model=model,temperature=0,max_tokens=400,extra_body={"thinking":{"type":"disabled"}})
instruction="""当前为第30天结束后的追问。D编号是记录日，按编号升序给出历史，原话中的今天、最近、明天均相对记录日。记录日和事情发生日可能不同。沿同一方面的记录辨认状态变化，问当时用当时的证据，问现在用最后一次明确更新，其他方面的变化不自动改写该状态。提问、转述或猜测不能当新事实。归纳只作线索，矛盾时优先采用按时间排列的用户原话。"""
def context(g,ids):
    if g=="E":
        return rule+"\n候选记忆："+json.dumps([bank[k] for k in ids],ensure_ascii=False),ids
    # 从原候选沿同主题的前后节点补齐，最多展开一层，按记录日去重。
    matched=[t for t in threads if set(ids).intersection(t["days"])]
    days=sorted({k for k in ids if k.startswith("D")}|{k for t in matched for k in t["days"]})
    refs=[k for k in ids if k.startswith("R")]
    history=dict(时间线=matched,按日原话={k:bank[k]["quote"] for k in days},归纳=[bank[k] for k in refs])
    return rule+instruction+json.dumps(history,ensure_ascii=False),days+refs

def main():
    local=root/".bge-small-zh"
    enc=SentenceTransformer(str(local) if local.exists() else "BAAI/bge-small-zh-v1.5",device="cpu")
    def vec(x):return enc.encode(x,normalize_embeddings=True,show_progress_bar=False)
    mat=vec([m["text"] for m in bank.values()])
    results={}
    path=root/"time-results.json"
    data=dict(params=params,questions=tests,source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),threads=threads,results=results)
    previous=json.loads((root/"six-results.json").read_text(encoding="utf8"))
    assert previous["source_sha256"]==data["source_sha256"]
    def request(n,g):
        t=time.perf_counter()
        q=tests[n-1][1]
        order=[list(bank)[i] for i in (mat@vec(q)).argsort()[::-1]]
        ids=[k for k in order if k.startswith("D")][:3]
        r=next(k for k in order if k.startswith("R"))
        ids.append(r)
        ids.extend(k for k in bank[r]["sources"] if k not in ids)
        if n<=12:assert previous["results"][f"{n:02}E"]["ids"]==ids
        prompt,selected=context(g,ids)
        return [dict(role="system",content=prompt),dict(role="user",content=q)],ids,selected,time.perf_counter()-t
    def post(messages,ids,selected,local_s):
        t=time.perf_counter()
        response=client.chat.completions.create(messages=messages,**params)
        elapsed=time.perf_counter()-t
        c=response.choices[0]
        assert c.finish_reason=="stop" and c.message.content
        return dict(base=ids,selected=selected,answer=c.message.content,usage=response.usage.model_dump(),local_s=local_s,api_s=elapsed,model=response.model,system=messages[0]["content"])
    jobs=[(n,g,j) for n in range(1,len(tests)+1) for g in "ET" for j in (1,2)]
    random.Random(517).shuffle(jobs)
    with ThreadPoolExecutor(4) as pool:
        futures={pool.submit(post,*request(n,g)):f"{n:02}{g}{j}" for n,g,j in jobs}
        for f in as_completed(futures):
            results[futures[f]]=f.result()
            if len(results)%12==0:print(len(results),flush=True)
            path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf8")
if __name__=="__main__":main()
