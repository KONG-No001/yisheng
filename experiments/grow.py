"""python experiments/grow.py [--until 30] [--log growth.json]"""
import argparse
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from events import root, ask, model

WRITE = """为虚构的对话增量整理记忆。只输出 JSON。今日用户原话是事实依据，原助手回复只证明助手说过什么，不能当作用户事实。候选可能无关，保留主体、计划、转述、否定和时间限制。
{"summary":"一句事件摘要","topics":["主题名"],"states":[{"key":"主体.属性","value":"值","quote":"今日用户逐字片段"}],"idea":null,"correction":null}
主题用已有的稳定短名，相关话题复用，必要时新建，最多两个。状态仅记录可持续追踪的事实或计划，如同一属性明确变化则复用原键。当天心情、临时要求、追问、猜测不作持续状态。不要把态度、知情与决定混为一谈。状态可以为空。
只有今天和历史用户原话共同支持有用的新认识时，idea 可为 {"text":"具体有限的跨日理解","sources":["旧日期编号","今日编号"],"replaces":"已有理解编号或空字符串"}。至少两天，不能把重复提问当新证据，不编造动机或性格，不重复旧理解。新证据限定旧理解时可替代。
用户明确纠正过去时，correction 为 {"targets":["被澄清的历史事件D编号或旧理解R编号"],"text":"澄清后的范围与事实","quote":"今日原话逐字片段"}，仅指向有关历史。被纠正的事件保留。没有明确纠正就为null。"""
READ = """你和同一个用户逐日对话。只根据候选资料和本轮输入用一两句自然回应。D是记录日，旧消息的今天仅指当日。推断可能有误，按用户原话、后续澄清和最新明确状态判断。不要复述无关历史，不知道就说明。返回JSON {"reply":"自然回复","used":["实际参考的历史编号，无则空数组"]}。"""
REFLECT = """比较今日用户原话与候选用户原话，归纳一条跨天才能看出的具体联系，如同一事物的变化、两次互动的不同需求、跨人物相似处。给出具体主体及条件，保留不确定性。不要发明关系、因果和性格，不要重复已有理解。今天只是追问、无新证据或没有实质联系时返回 {"idea":null}。否则返回 {"idea":{"text":"独立表述","sources":["历史日编号","今日编号"],"replaces":""}}。只有更新同一认识时才将 replaces 填为旧 R 编号。"""
TOPIC = """只看今天用户原话，给事件选一个具体短主题。仅在同一件事或同一主体同类需求延续时复用已有主题。完全无关请务必新建主题。不得依据其它资料猜测。返回 JSON {"topic":"主题名"}。"""

def call(prompt, data):
    return ask(prompt+" 仅输出 JSON。",json.dumps(data,ensure_ascii=False))

class Network:
    def __init__(self, encode):
        self.encode=encode
        self.nodes={}
        self.vectors={}
        self.active=set()
        self.topics=defaultdict(list)
        self.states={}
        self.notes=defaultdict(list)

    def commit(self, row):
        for node in row["added"]:
            k=node["id"]
            self.nodes[k]=node
            self.active.add(k)
            if k.startswith(("D","R")):
                self.vectors[k]=self.encode(node["text"])
            for topic in node.get("topics", []):
                self.topics[topic].append(k)
            if "key" in node:
                self.states[node["key"]]=k
        for a,rel,b in row["edges"]:
            if rel=="替代":
                self.active.discard(b)
            if rel=="澄清":
                self.notes[b].append(a)
                if b.startswith("R"):
                    self.active.discard(b)

    def recall(self, user, reverse=False):
        q=self.encode(user)
        scores={k:float(v@q) for k,v in self.vectors.items() if k in self.active}
        rank=sorted(scores,key=scores.get,reverse=True)
        seeds=[k for k in rank if k.startswith("D")][:3]+[k for k in rank if k.startswith("R")][:1]
        days={k for k in seeds if k.startswith("D")}
        for k in seeds:
            days.update(self.nodes[k].get("sources",[]))
        for k in sorted(days):
            for topic in self.nodes[k]["topics"]:
                days.update(self.topics[topic])
        if reverse:
            # 仅展开一次，避免沿新候选递归扫描整个网络。
            # 旧理解不进入上下文，只借它的来源索引找回原话。
            before=days.copy()
            extra=[k for k in rank if k.startswith("R") and k not in seeds
                   and len(days.intersection(self.nodes[k]["sources"]))>=2
                   and set(self.nodes[k]["sources"])-days][:2]
            for k in extra:
                days.update(self.nodes[k]["sources"])
            for k in reversed(self.nodes):
                if k.startswith("R") and k not in self.active:
                    refs=set(self.nodes[k]["sources"])
                    if len(before & refs)>=2 and refs-days:
                        days.update(refs)
                        break
        else:
            extra=[]
        notes={n for k in days for n in self.notes[k]}
        days.update(self.nodes[n]["day"] for n in notes)
        states=[k for k in self.states.values() if self.nodes[k]["day"] in days or
                any(self.nodes[s].get("key")==self.nodes[k]["key"] and self.nodes[s]["day"] in days
                    for s in self.nodes if s.startswith("S"))]
        chosen=sorted(days)+[k for k in seeds if k.startswith("R")]+extra+sorted(notes)+states
        history=[self.nodes[k] for k in chosen]
        return dict(seeds={k:round(scores[k],4) for k in seeds},expanded=chosen),history

    def delta(self, day, user, reply, response):
        num=day[1:]
        topics=list(dict.fromkeys(response["topics"]))[:2]
        if not topics or not all(isinstance(t,str) and t.strip() for t in topics):
            raise ValueError("主题无效")
        nodes=[dict(id=day,text=response["summary"],quote=user,reply=reply,topics=topics)]
        edges=[]
        for t in topics:
            if self.topics.get(t):
                edges.append([self.topics[t][-1],"后续·"+t,day])
        seen=set()
        skipped=[]
        for j,s in enumerate(response.get("states") or []):
            key=s["key"]
            if key in seen or not s["quote"].strip() or s["quote"] not in user:
                raise ValueError("状态证据无效")
            seen.add(key)
            prev=self.states.get(key)
            if s["quote"].strip().endswith(("？","?")) or (prev and self.nodes[prev]["text"]==s["value"]):
                skipped.append(s)
                continue
            k=f"S{num}_{j+1}"
            nodes.append(dict(id=k,day=day,key=key,text=s["value"],quote=s["quote"]))
            edges.append([k,"依据",day])
            if prev:edges.append([k,"替代",prev])
        c=response.get("correction")
        if c:
            k="C"+num
            if not c["quote"].strip() or c["quote"] not in user or not c["targets"]:
                raise ValueError("澄清证据无效")
            nodes.append(dict(id=k,day=day,text=c["text"],quote=c["quote"]))
            edges.append([k,"依据",day])
            for target in set(c["targets"]):
                if target not in self.active or not target.startswith(("D","R")):
                    raise ValueError("澄清目标无效")
                edges.append([k,"澄清",target])
        idea=response.get("idea")
        if idea:
            refs=sorted(set(idea["sources"]))
            if day not in refs or len(refs)<2 or any(x!=day and (x not in self.nodes or not x.startswith("D")) for x in refs):
                raise ValueError("归纳证据无效")
            k="R"+num
            nodes.append(dict(id=k,text=idea["text"],sources=refs))
            edges.extend([k,"归纳自",x] for x in refs)
            old=idea.get("replaces")
            if old:
                if old not in self.active or not old.startswith("R"):
                    raise ValueError("替代目标无效")
                edges.append([k,"替代",old])
        return dict(added=nodes,edges=edges,skipped=skipped)


def run():
    from sentence_transformers import SentenceTransformer
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--until",type=int,default=30)
    parser.add_argument("--log",type=Path,default=root/"growth.json")
    args=parser.parse_args()
    local=root/".bge-small-zh"
    encoder=SentenceTransformer(str(local) if local.exists() else "BAAI/bge-small-zh-v1.5",device="cpu")
    net=Network(lambda x:encoder.encode(x,normalize_embeddings=True,show_progress_bar=False))
    path=args.log
    log=json.loads(path.read_text(encoding="utf8")) if path.exists() else []
    # 只取原始问答，忽略月度摘要、旧归纳、未来时间线及旧检索结果。
    pairs=[(r["id"],r["user"],r["reply"]) for r in json.loads((root/"month-result.json").read_text(encoding="utf8"))]
    for i,row in enumerate(log):
        e=row["added"][0]
        assert (e["id"],e["quote"],e["reply"])==pairs[i]
        net.commit(row)
    with ThreadPoolExecutor(3) as pool:
        for day,user,reply in pairs[len(log):args.until]:
            trace,history=net.recall(user)
            # 预测只见旧网络；写入采用固定的原回复，不把实验生成的回复混入下一天。
            pending=pool.submit(call,READ,dict(day=day,user=user,history=history))
            topic=pool.submit(call,TOPIC,dict(user=user,existing=list(net.topics)))
            reflection=pool.submit(call,REFLECT,dict(today={day:user},
                past={m["id"]:m["quote"] for m in history if m["id"].startswith("D")},
                ideas=[net.nodes[k] for k in sorted(net.active) if k.startswith("R")]))
            payload=dict(day=day,user=user,original_reply=reply,topics=dict(net.topics),
                         states={key:net.nodes[k]["text"] for key,k in net.states.items()},
                         ideas=[net.nodes[k] for k in sorted(net.active) if k.startswith("R")],
                         candidates=history)
            for attempt in range(3):
                try:
                    result=call(WRITE+"本次仅输出summary、states、correction。状态键统一用人名或用户作为主体。班次、决定、是否告知等明确事实应记录。",payload)
                    result["topics"]=[topic.result()["topic"]]
                    result["idea"]=reflection.result()["idea"] if attempt==0 else call(REFLECT,payload)["idea"]
                    change=net.delta(day,user,reply,result)
                    break
                except (KeyError,ValueError,TypeError) as exc:
                    if attempt==2:raise
                    payload["retry"]=str(exc)
            prediction=pending.result()
            row=dict(day=day,model=model,**trace,prediction=prediction,**change)
            net.commit(row)
            row.update(active=sorted(net.active),states=dict(net.states))
            log.append(row)
            temp=path.with_suffix(".tmp")
            temp.write_text(json.dumps(log,ensure_ascii=False,indent=2),encoding="utf8")
            temp.replace(path)
            print(day,change["edges"],flush=True)
if __name__=="__main__":run()
