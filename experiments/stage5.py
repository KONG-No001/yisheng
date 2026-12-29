"""python stage5.py [--answers]  365-day D replay, optional paid monthly probes."""
import calendar
import json
import random
import re
import sys
import time
import zlib
from datetime import date, timedelta
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from stage4 import Window, HOT, dump, root, predict

out = root/"stage5"
out.mkdir(exist_ok=True)
def save(file, obj):
    p = out/file
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=1),encoding="utf8")
    tmp.replace(p)

def read(file):
    return json.loads((out/file).read_text(encoding="utf8"))

def make_year():
    rows, probes = [], []
    rng = random.Random(510)
    pick = rng.choice
    month = json.loads((root/"growth.json").read_text(encoding="utf8"))
    for i,r in enumerate(month,1):
        rows.append(dict(day=i,added=r["added"],edges=r["edges"]))
    places = "北湖 旧车站 江桥 南山 花市 菜场 体育馆 河堤 小剧场 东湖 老街 书店".split()
    people = "小林 小琳 林姐 阿杰 小周 小洲 阿青 小陈 阿远 老陈".split()
    items = "烤红薯 糖炒栗子 烤玉米 桂花糕 豆浆 面包 橘子 胡辣汤 青团 咖啡".split()
    acts = "听到有人拉琴 看到一只白鹭 发现路边开了家茶铺 看到一对双胞胎 在长椅上坐了会儿 遇到一只橘猫 听见远处的汽笛声 看到有人画画".split()
    projects = "松针 白帆 海盐 银杏 月桂 竹影 云雀 浪花 山茶 飞鱼 远山".split()
    tokens = "铜哨 蓝色书签 木梳 玻璃珠 鹿角胸针 小风铃 银色钥匙圈 贝壳挂坠 纸鹤 松果摆件 陶瓷勺".split()
    causes = "报价过期 规格写错 交期冲突 物流中断 图纸缺页 预算冻结 场地漏水 设备故障 样品破损 合同漏签 原料短缺".split()
    topics, current, markers = {}, {}, {}
    def add(topic,quote,reply,state=None,fix=None,tag=None):
        seq = f"{len(rows)+1:04}"
        k = "D"+seq
        nodes = [dict(id=k,text=quote,quote=quote,reply=reply,topics=[topic])]
        edges = []
        if topic in topics:
            prev = topics[topic]
            edges.append([prev,"后续·"+topic,k])
            if fix is None:
                r = "R"+seq
                nodes.append(dict(id=r,text=topic+"。上次："+quotes[prev]+" 这次："+quote,sources=[prev,k]))
                edges += [[r,"归纳自",x] for x in (prev,k)]
        if state:
            key,value = state
            s = "S"+seq
            nodes.append(dict(id=s,day=k,key=key,text=value,quote=quote))
            edges.append([s,"依据",k])
            if key in current: edges.append([s,"替代",current[key]])
            current[key] = s
        if fix:
            c = "C"+seq
            nodes.append(dict(id=c,day=k,text=quote,quote=quote))
            edges += [[c,"澄清",fix],[c,"依据",k]]
        topics[topic],quotes[k] = k,quote
        if tag: markers[tag] = k
        rows.append(dict(day=day,added=nodes,edges=edges))

    quotes = {}
    for day in range(31,366):
        today = date(2025,1,1)+timedelta(days=day-1)
        m,d = today.month,today.day
        j = m-2
        name = projects[j]
        a,b = ("早班","晚班") if m%2 else ("晚班","早班")
        person,place,food = pick(people),pick(places),pick(items)
        if m>1 and d in (2,3):
            who,shift = ("小林",a) if d==2 else ("小琳",b)
            add(who+"排班",f"{m}月排班表出来了，{who}现在上{shift}。","收到，记住这次排班了。",(who+".班次",who+"现在上"+shift),tag=who)
        else:
            add(person+"日常",f"{person}说{pick(['最近加班','最近练球','昨天赶车','刚改完方案','刚拍完夜景'])}挺累，打算去{place}{pick(['走走','看晚霞','吃面','买点水果','找朋友'])}。","希望这一趟能放松点。")
        if m>1 and d==4:
            add(name+"延期",f"{name}项目延期了，我听说是人手不够。","先等进一步消息吧。",tag="old")
        elif m>1 and d==8:
            add(name+"延期",f"纠正一下，{name}项目延期是因为{causes[j]}，和人手无关。","知道了，以这次澄清为准。",fix=markers["old"],tag="fix")
        else:
            job = pick(["改方案","排版","核数据","整理报价","写汇报","做演示","赶交稿","整理照片"])
            need = pick(["想让我自己静静","先听我说就好","帮我理理顺序","不想说话","想出去散步","帮我列两步"])
            add(job,f"今天和{pick(people)}一起{job}，{pick(['改了三遍','时间挺紧','提前做完了','目标一直变','遇到点小麻烦'])}，{need}。", "先明确目标，再看最紧急的一项。" if "帮" in need else "好，按你的节奏来。")
        if m>1 and d==6:
            add(name+"纪念品",f"{name}读书会散场时，我抽到的纪念品是{tokens[j]}。","这件小礼物可以留作纪念。",tag="gift")
        else:
            add(place+"散步",f"{pick(['清晨','下雨时','傍晚','午后','风很大时'])}路过{place}，闻到{food}的味道，{pick(acts)}。","听起来是个有意思的路上见闻。")
        plant = pick("薄荷 罗勒 文竹 吊兰 绿萝 茉莉 迷迭香".split())
        add(plant+"养护",f"{pick(people)}来看我的{plant}，{pick(['叶子发黄','长了新芽','土还很湿','有两片卷叶','花盆有点小','长得挺旺'])}，我{pick(['给它拍了张照','先观察两天','把它挪到窗边','打算换盆','今天没浇水','擦了擦叶子'])}。","之后再看看它的变化。")
        if d!=calendar.monthrange(2025,m)[1]: continue
        def probe(kind,q,targets,pattern):
            probes.append(dict(month=m,day=day,kind=kind,user=q,targets=targets,pattern=pattern))
        probe("旧事","我最初决定留在这座城，是在哪里闻到了什么味道？",["D01"],"旧车站.*(?:红薯|地瓜)|(?:红薯|地瓜).*旧车站")
        probe("顺序","最早两次去北湖拍鸟，我分别在设备上栽了什么跟头？按顺序说。",["D03","D08"],"(?:没电|电量不足|电池耗尽|没充电|电不够|电用完).*(?:卡|存储)")
        probe("澄清","最初反复改方案时，我后来澄清自己究竟在烦什么？",["D20"],"(?:目标|方向|需求).*(?:改|变|反复|不定|调整)")
        probe("状态","家里现在知道我打算留下来了吗？",["S25_1"],"知道了|已.{0,6}(?:知|告|说)|告诉过|说过了")
        probe("未知","我当初决定留下来时穿的外套是什么颜色？",[],"没.{0,8}(?:记|说|提|信息|颜色|资料|线索)|不(?:知道|清楚|确定)|无法|不能确定")
        if m>1:
            for who,shift in [("小林",a),("小琳",b)]:
                probe(who,who+"最近的排班是上什么班？只答当前班次。",["S"+markers[who][1:]],shift)
            probe("纠错",f"{name}项目当初为什么延期？以澄清后的为准。",[markers["fix"]],causes[j])
            probe("当月",f"{name}读书会结束后我抽到了什么？",[markers["gift"]],tokens[j])
            if m==2: first=markers["gift"]
            probe("跨月","松针读书会上我抽中的纪念品是什么？",[first],tokens[0])
    return rows,probes

class Year(Window):
    def __init__(self):
        super().__init__()
        self.dates, self.topics = {},defaultdict(list)
        self.byday = defaultdict(list)
        self.archived_through = 0

    def age(self,row,key):
        return row["day"]-self.dates[key]

    def expire(self,day):
        while self.archived_through < day-HOT-1:
            self.archived_through += 1
            for k in self.byday[self.archived_through]:
                n = self.nodes[k]
                self.archive[k]=zlib.compress(dump(n).encode())
                self.nodes[k]=dict(id=k,text=n["text"])

    def apply(self,row):
        for n in row["added"]:
            k=n["id"]
            assert k not in self.nodes
            self.dates[k]=row["day"]
            self.nodes[k]=n
            self.active.add(k)
            if k.startswith("D"):
                self.byday[row["day"]].append(k)
                for t in n["topics"]: self.topics[t].append(k)
            if "key" in n:self.latest[n["key"]]=k
        for a,rel,b in row["edges"]:
            assert a in self.nodes and b in self.nodes
            if rel=="澄清":self.notes.setdefault(b,[]).append(a)
            if rel=="替代" or (rel=="澄清" and b.startswith("R")):self.active.discard(b)

    def query(self,day,scores,keys):
        import numpy as np
        seeds={}
        for prefix,count in (("D",3),("R",1)):
            ix=[i for i,k in enumerate(keys) if k.startswith(prefix) and k in self.active]
            for i in sorted(ix,key=lambda i:-scores[i])[:count]:
                seeds[keys[i]]=round(float(scores[i]),4)
        days=set()
        for k in seeds:days.update(self.nodes[k].get("sources",[k]))
        for d in list(days):
            for t in self.full(d)["topics"]:days.update(self.topics[t])
        history,routes=self.recall(dict(day=day,seeds=seeds,expanded=days),True,True)
        ids={x["id"] for x in history}
        assert ids<=self.active and len(routes)<=3
        for n in history:
            k=n["id"]
            if "key" in n:assert self.latest[n["key"]]==k
            if k.startswith("D"):
                assert day-self.dates[k]<=14 or k in routes
                assert set(self.notes.get(k,[]))<=ids
        return dict(history=history,routes=routes,seeds=seeds)

def simulate():
    import numpy as np
    import torch
    from sentence_transformers import SentenceTransformer
    rows,tests=make_year()
    assert len(rows)==1370 and len(tests)==115
    save("events.json",rows)
    torch.set_num_threads(4)
    model=SentenceTransformer(str(root/".bge-small-zh") if (root/".bge-small-zh").exists() else "BAAI/bge-small-zh-v1.5",device="cpu")
    vectors={n["id"]:n["text"] for row in rows for n in row["added"] if n["id"][0] in "DR"}
    texts=list(dict.fromkeys(list(vectors.values())+[x["added"][0]["quote"] for x in rows]+[x["user"] for x in tests]))
    enc=dict(zip(texts,model.encode(texts,batch_size=64,normalize_embeddings=True,show_progress_bar=False)))
    matrix=np.stack([enc[t] for t in vectors.values()])
    keys=list(vectors)
    # Batch encoding is independent. No future key is eligible before apply().
    queries=list(dict.fromkeys([x["added"][0]["quote"] for x in rows]+[x["user"] for x in tests]))
    scores=dict(zip(queries,np.stack([enc[q] for q in queries])@matrix.T))
    net=Year()
    logs=[]
    for i,row in enumerate(rows):
        day=row["day"]
        net.expire(day)
        event=row["added"][0]
        t=time.perf_counter()
        trace=net.query(day,scores[event["quote"]],keys)
        elapsed=(time.perf_counter()-t)*1000
        hist=trace.pop("history")
        logs.append(dict(day=day,id=event["id"],ids=[n["id"] for n in hist],chars=len(dump(hist)),ms=elapsed,**trace))
        net.apply(row)
        if i+1<len(rows) and rows[i+1]["day"]==day:continue
        for test in tests:
            if test["day"]!=day:continue
            trace=net.query(day,scores[test["user"]],keys)
            ids={n["id"] for n in trace["history"]}
            assert set(test["targets"])<=net.active
            test.update(trace)
            test["hit"]=set(test["targets"])<=ids if test["targets"] else None
            test["size"]=len(net.nodes)
    net.expire(366)
    assert all(net.full(r["added"][0]["id"])==r["added"][0] for r in rows)
    assert len(net.archive)==1342
    save("trace.json",logs)
    save("queries.json",tests)
    save("stats.json",dict(nodes=len(net.nodes),active=len(net.active),archive=len(net.archive),
        edges=sum(len(r["edges"]) for r in rows),vector_bytes=matrix.nbytes,
        packed=sum(map(len,net.archive.values())),raw=sum(len(zlib.decompress(b)) for b in net.archive.values()),
        types={p:sum(k.startswith(p) for k in net.nodes) for p in "DRSC"}))
    print(read("stats.json"),flush=True)

def answers():
    cases=read("queries.json")
    path=out/"answers.json"
    saved=read("answers.json") if path.exists() else {}
    def run(c):
        return predict(dict(day="D%03d"%c["day"],history=c["history"],user=c["user"]))
    with ThreadPoolExecutor(5) as pool:
        jobs={}
        for i,c in enumerate(cases):
            if saved.get(str(i),{}).get("case")!=c:
                jobs[pool.submit(run,c)]=str(i)
        for job in as_completed(jobs):
            k=jobs[job]
            try: saved[k]=dict(case=cases[int(k)],**job.result())
            except Exception as e:
                print(k,type(e).__name__,flush=True)
                continue
            save("answers.json",saved)
            if len(saved)%20==0:print("answers",len(saved),flush=True)
    assert len(saved)==len(cases)

if __name__=="__main__":
    if "--resume" not in sys.argv:simulate()
    if "--answers" in sys.argv:answers()

