"""按天模拟，仅读取已完成的历史。运行 python experiments/month.py。"""
import json
from events import root, model, ask
from sentence_transformers import SentenceTransformer

days = """下雨了，在旧车站躲雨，闻到烤红薯的味道。那一刻我突然决定不去深圳了，想留在这座城。这个决定还没告诉家里。
刚加完班，脑子嗡嗡的，今晚不想说话。
周末想去北湖拍鸟。上次到了才发现相机没电，这次得记得充电。
方案来回改了三遍又换回第一版，别替我安排，我就想说两句。
小林说他累得一句话也不想说了，他最近一直值夜班。
今天在楼下买了盆薄荷，放厨房窗台了。
明天交稿，脑子乱得很。数据还没核，版也没排，帮我排个先后。
去北湖扑了个空，电倒是充足，偏偏忘了带存储卡。
今天下雨，鞋全湿了，回家只想泡个脚。
刚才跟同事说完那些烂事，舒服多了。我有时候就是得把事情说出来。
薄荷叶子发黄，土还是湿的，今天先不浇了。
小林说他想去深圳试试，问我要不要一起去。我没答应。
加班到现在，今天让我安静一会儿吧。
周六还去北湖，帮我想想前两次拍鸟都栽在哪儿了？
拍到一只翠鸟了！出门前我把卡插进相机，顺便试拍了一张。
临时要做汇报，资料一团乱，先别安慰我，帮我列两个最先做的动作。
今天没什么大事，做了碗面，放了几片自己种的薄荷。
小林换到白班了，他说现在下班还有力气打球。
又改方案，真烦。今晚你先听我说，别给建议。
我得澄清一下，改方案那几次，我烦的是目标一直变，不是工作量大。别把它们都理解成我累了。
今天坐公交过桥，看见晚霞照在江面上。
刚买了个二手镜头，想拿去拍夜景。
你觉得我遇到工作上的麻烦，是不是总不想听建议？
今天在超市买了几个红薯，打算蒸着吃。
家里终于知道我打算留下来了。说出口以后松了口气。
今天小林又说累了。你还记得他之前上什么班，后来怎么变了吗？
今天工作把我耗空了。不过我想让你帮我排排明天的任务。
傍晚又在站台避雨，风一吹，飘来一股烤地瓜的甜味。那种感觉一下就回来了。
我当初决定留下来的那个傍晚，穿的是什么颜色的外套？
这一个月下来，你发现我什么时候想被听见，什么时候想让你帮忙？能举具体例子吗？""".splitlines()
assert len(days)==30
respond = """模拟日常对话。只可见今天的话和候选旧资料。用一至三句自然回应。候选可无关，推断可错，用户原话优先。不要为了展示记忆而提旧事。未知就说不清楚。另给本轮事件摘要，保留主体、用户原意和助手实际回应，助手的猜测不能变成用户事实。输出 JSON {"reply":"...","used":["实际参考的候选ID，没有则空数组"],"summary":"..."}。"""
reflect = """根据这些虚构用户原话复核历史理解。可提炼0至2条跨天才看出的新理解，避免重复，保留情境和差异。不把助手推测当证据。每条至少指向两天，引用支持它的原话编号。若用户澄清推翻或限定旧理解，在retire中给旧编号并在新理解中保留修正依据。无新发现允许空数组。输出JSON {"retire":[],"new":[{"text":"简短独立的理解","sources":["D01","D02"]}]}。"""
def call(rule,ctx):
    return ask(rule,json.dumps(ctx,ensure_ascii=False))

def run():
    local=root/".bge-small-zh"
    enc=SentenceTransformer(str(local) if local.exists() else "BAAI/bge-small-zh-v1.5",device="cpu")
    def vec(s):
        return enc.encode(s,normalize_embeddings=True,show_progress_bar=False)
    out=root/"month-result.json"
    log=json.loads(out.read_text(encoding="utf-8")) if out.exists() else []
    assert [t["user"] for t in log]==days[:len(log)]
    bank={}
    vectors={}
    def add(row):
        for key in row["retire"]:
            bank.pop(key)
        for item in [row["event"],*row["new"]]:
            bank[item["id"]]=item
            vectors[item["id"]]=vec(item["text"])
    for row in log: add(row)
    for n,user in enumerate(days[len(log):],len(log)+1):
        key=f"D{n:02}"
        q=vec(user)
        order=sorted(bank,key=lambda k:float(q @ vectors[k]),reverse=True)
        take=[k for k in order if k.startswith("D")][:3]+[k for k in order if k.startswith("R")][:1]
        r=call(respond,dict(day=key,user=user,history=[bank[k] for k in take]))
        row=dict(id=key,user=user,reply=r["reply"],used=r["used"],candidates=take,
                 scores={k:round(float(q@vectors[k]),4) for k in order},
                 event=dict(id=key,text=r["summary"],quote=user),new=[],retire=[])
        if n%5==0:
            quotes={t["id"]:t["user"] for t in log+[row]}
            active={k:v for k,v in bank.items() if k.startswith("R")}
            change=call(reflect,dict(user_quotes=quotes,old=active))
            for j,m in enumerate(change["new"],1):
                if len(set(m["sources"]))>=2 and set(m["sources"])<=quotes.keys():
                    row["new"].append(dict(id=f"R{n}_{j}",text=m["text"],sources=m["sources"]))
            row["retire"]=[k for k in set(change["retire"]) if k in active]
        add(row)
        log.append(row)
        out.write_text(json.dumps(log,ensure_ascii=False,indent=2),encoding="utf-8")
        print(key,take,r["used"],r["reply"],row["new"],row["retire"],flush=True)
if __name__=="__main__":
    run()
