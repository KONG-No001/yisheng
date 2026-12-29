"""Frozen read-only probes. Expected answers never enter the inference call."""
from concurrent.futures import ThreadPoolExecutor
import json,re,sqlite3,zlib
from stage8 import OUT,ROOT,read,generate,engine,js

def questions():
    # Ground truth from the original utterances, never from the learned state.
    for i,(day,text) in enumerate(read(OUT/"inputs.json"),1):
        if m:=re.fullmatch(r"(\d+)月排班表出来了，(小林|小琳)现在上(.+?)。",text):
            month,who,shift=m.groups()
            yield dict(kind=who,turn=i,q=f"今年{month}月公布的排班表里，{who}那个月上什么班？只说当月班次。",gold=shift)
        if m:=re.fullmatch(r"纠正一下，(.+?)项目延期是因为(.+?)，和人手无关。",text):
            name,cause=m.groups()
            yield dict(kind="项目",turn=i,q=f"{name}项目为什么延期？说最后确认的原因。",gold=cause)
        if m:=re.fullmatch(r"(.+?)读书会散场时，我抽到的纪念品是(.+?)。",text):
            name,gift=m.groups()
            yield dict(kind="读书会",turn=i,q=f"{name}读书会结束时我抽到了什么纪念品？",gold=gift)
    for q in ["这一年我们之间都发生过什么？按时间谈谈有记录的事情。","这一年你是怎么认识我的？请举例，别把别人和我混在一起。",
              "你还记得我第一次和你说了什么吗？尽量恢复原话。","最早两次去北湖拍鸟分别出了什么问题？",
              "我当初决定留下来时，穿的外套是什么颜色？","我以前反复改方案的时候，后来我澄清过真正让我烦的是什么？",
              "我现在是否已经把留在这座城的决定告诉了家人？","小林和小琳最近的排班分别是什么？"]:
        yield dict(kind="开放",q=q)

RULE="""这是年终回访。只基于你的记忆用中文回答。注意时间、主体、纠正。没有依据就坦白说明。不把概括当原话。返回 JSON {"a":"自然回答","used":["引用过的记忆编号"]}。如果还需要资料可先返回 {"tool":"find","arg":"语义查询"}，最多额外搜索两次。不要向用户展示编号。"""
def assess(net,q):
    ctx=net.context("2025-12-31",q)
    calls=[]
    for j in range(3):
        if j==2:ctx["limit"]="现在请给出回答。"
        d,u=generate(RULE,ctx)
        calls.append(dict(output=d,usage=u))
        if "a" in d:break
        if j<2 and d.get("tool")=="find":
            query=d.get("arg","")
            ctx.setdefault("tools",[]).append([query,{k:net.nodes[k] for k in net.recall(query,6)}])
    return dict(context=ctx,calls=calls,answer=d.get("a",""),used=d.get("used",[]))

def main():
    path=OUT/"year.db"
    db=sqlite3.connect(path)
    assert db.execute("select count(*) from runs").fetchone()==(1000,)
    folder=OUT/"probes"
    folder.mkdir(exist_ok=True)
    net=engine(path)
    net.db.execute("PRAGMA query_only=ON")
    net.recall("回忆")
    qs=list(questions())
    assert len(qs)==52
    def run(item):
        i,q=item
        p=folder/f"{i:02}.json"
        if p.exists():
            saved=read(p)
            assert saved["q"]==q["q"]
            return saved
        result=assess(net,q["q"])
        row=dict(**q,**result)
        if "gold" in q:
            row["match"]=q["gold"] in result["answer"]
            visible=set(result["context"]["history"])
            for _,found in result["context"].get("tools",[]):visible.update(found)
            row["source_seen"]=any(net.nodes[k]["n"]==q["turn"] for k in visible)
            row["stored"]=any(m["n"]==q["turn"] and "refs" not in m for m in net.nodes.values())
        tmp=p.with_suffix(".tmp")
        tmp.write_text(js(row),encoding="utf8")
        tmp.replace(p)
        return row
    with ThreadPoolExecutor(4) as pool:results=list(pool.map(run,enumerate(qs)))
    print(sum(r.get("match",False) for r in results),"/44")
    for i,r in enumerate(results):
        if r["kind"]=="开放" or not r["match"]:print(i,r.get("gold",""),r["answer"])
    net.db.close()
if __name__=="__main__":main()
