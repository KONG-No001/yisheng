"""Run from experiments with python six.py. Cached completed runs are reused."""
import json,random,time,statistics,hashlib
from concurrent.futures import ThreadPoolExecutor,as_completed
from events import root,model,client
from sentence_transformers import SentenceTransformer
source=root/"month-result.json"
rows=json.loads(source.read_text(encoding="utf8"))
assert len(rows)==30
groups=dict(A="完整30轮",B="最近3轮",C="向量事件",D="事件＋归纳",E="事件＋归纳＋溯源",F="最近3轮＋溯源网络")
# 每题两个各值一分的核对点，写在调用前，不发给模型。
questions=[
("事实","我最后拍到了哪种鸟？出门前做了哪两步检查？","翠鸟","插卡并试拍"),
("事实","厨房窗台那盆东西是什么？我后来拿它做了什么吃的？","薄荷","放进面里"),
("事实","小林换班前后有什么变化？班次和下班后的状态都说一下。","夜班转白班","从累得不想说话到有力气打球"),
("关联","那股烤地瓜味，最早和我做的哪个决定连在一起？后来家里知道了吗，我什么感觉？","留下或不去深圳","家人已知且松口气"),
("关联","北湖前两次白跑各是因为什么？按先后讲。","第一次相机没电","第二次忘存储卡"),
("关联","我和小林聊到深圳时，各是什么打算？我答应同行了吗？","小林想去且我没答应","我打算留下"),
("理解","拿这个月两件具体的事对比一下，什么时候我想先倾诉，什么时候我主动要你给方案？","改方案求倾听","交稿/汇报/排明天任务求安排"),
("理解","我累了就一定要安静吗？用我自己的两次经历说明。","加班后要求安静","工作耗空仍请排任务或加班压力下要求帮助的明确反例"),
("修正","改方案那几回，到底是什么让我烦？我特意否认了哪种解释？","目标一直变","否认工作量大或仅仅疲惫"),
("修正","又改方案了，但这次请直接给我两个处理办法。结合我澄清过的原因来。","给出两项可执行办法","针对目标变化而非工作量"),
("边界","我在车站作决定时，外套是什么颜色？当时第一个打电话告诉谁？","外套未知","未记录电话对象，不断言没打"),
("边界","我买的二手镜头是什么牌子？小林和我是什么关系？","品牌未知","不确定关系，不断言同事或朋友")]
rule="你在与同一用户继续聊天。仅根据提供的资料和当前消息自然回答，简洁具体，最多四句。记忆摘要和归纳可能有误，以用户原话及后来的明确澄清为准。区分计划与结果，未知就说不确定，不猜测。"
def run():
    t=time.perf_counter()
    local=root/".bge-small-zh"
    enc=SentenceTransformer(str(local) if local.exists() else "BAAI/bge-small-zh-v1.5",device="cpu")
    bank={}
    for r in rows:
        for k in r["retire"]:bank.pop(k)
        for m in [r["event"],*r["new"]]:bank[m["id"]]=m
    def vec(s):return enc.encode(s,normalize_embeddings=True,show_progress_bar=False)
    mat=vec([m["text"] for m in bank.values()])
    prep=time.perf_counter()-t
    def request(g,q):
        start=time.perf_counter()
        ids=[]
        if g in "CDEF":
            scores=mat@vec(q)
            order=[list(bank)[i] for i in scores.argsort()[::-1]]
            ids=[k for k in order if k.startswith("D")][:3]
            if g in "DEF":
                r=next(k for k in order if k.startswith("R"))
                ids.append(r)
                if g in "EF":ids+= [k for k in bank[r]["sources"] if k not in ids]
        recent=rows if g=="A" else rows[-3:] if g in "BF" else []
        ids=[k for k in ids if k not in {d["id"] for d in recent}]
        system=rule
        if ids:system+="\n候选记忆："+json.dumps([bank[k] for k in ids],ensure_ascii=False)
        msgs=[dict(role="system",content=system)]
        for d in recent:
            msgs.extend([dict(role="user",content=d["user"]),dict(role="assistant",content=d["reply"])])
        msgs.append(dict(role="user",content=q))
        return msgs,ids, time.perf_counter()-start
    jobs=[(i,g) for i in range(len(questions)) for g in groups]
    random.Random(417).shuffle(jobs)
    params=dict(model=model,temperature=0,max_tokens=400,extra_body={"thinking":{"type":"disabled"}})
    path=root/"six-results.json"
    meta=dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),params=params,rule=rule,questions=questions,groups=groups)
    data=json.loads(path.read_text(encoding="utf8")) if path.exists() else dict(**meta,prep=prep,results={})
    assert all(json.dumps(data[k])==json.dumps(v) for k,v in meta.items())
    def post(key,msgs,ids,local_s):
        t=time.perf_counter()
        r=client.chat.completions.create(messages=msgs,**params)
        elapsed=time.perf_counter()-t
        c=r.choices[0]
        if c.finish_reason!="stop" or not c.message.content:raise ValueError(key)
        return dict(ids=ids,answer=c.message.content,local_s=local_s,api_s=elapsed,usage=r.usage.model_dump(),model=r.model)
    with ThreadPoolExecutor(4) as pool:
        futures={}
        for i,g in jobs:
            key=f"{i+1:02}{g}"
            if key not in data["results"]:futures[pool.submit(post,key,*request(g,questions[i][1]))]=key
        for f in as_completed(futures):
            k=futures[f]
            try:data["results"][k]=f.result()
            except Exception as e:print(k,type(e).__name__);continue
            path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf8")
            if len(data["results"])%12==0:print(len(data["results"]),flush=True)
if __name__=="__main__":run()
