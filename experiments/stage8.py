"""Run or resume the serial year from experiments with python stage8.py."""
import sys,json,time,random,calendar
from pathlib import Path
from datetime import date,timedelta
from yisheng import Engine
from yisheng.engine import js
ROOT=Path(__file__).resolve().parent
OUT=ROOT/"stage8"
OUT.mkdir(exist_ok=True)
def read(p):return json.loads(p.read_text(encoding="utf8"))
def schedule():
    # Only user utterances cross from the old run.
    pool={}
    for row in read(ROOT/"stage5/events.json"):
        pool.setdefault(row["day"],[]).append(row["added"][0]["quote"])
    rng=random.Random(800)
    two=set(rng.sample(range(31,366),35))
    stream=[]
    for d,items in pool.items():
        dt=date(2025,1,1)+timedelta(days=d-1)
        if d>30:
            keep=2 if d in two else 3
            slots=[0,1,2,3]
            rng.shuffle(slots)
            special={2:0,3:0,4:1,6:2,8:1}.get(dt.day)
            if special is not None:slots.remove(special);slots.insert(0,special)
            items=[items[i] for i in sorted(slots[:keep])]
            if dt.month in [2,5,8,11] and dt.day==10:
                topic={2:"气味与亲人",5:"码头潮水与石阶",8:"遗忘和整理桌面",11:"渡船与遗忘"}[dt.month]
                items[-1]=f"帮我在本地资料库查关于{topic}的那段。先概述一下就暂停，等我回来再把当时的原文做成摘录卡，背面写出处。"
            if dt.month in [2,5,8,11] and dt.day==23:
                items[-1]="我回来了，接着把上次暂停的那张摘录卡做好吧，按当时查到的版本。"
        for text in items:stream.append([dt.isoformat(),text])
    assert len(stream)==1000 and len(set(d for d,q in stream))==365
    return stream

def library(day):
    docs=read(ROOT/"stage6/library.json")
    dt=date.fromisoformat(day)
    if dt.day>=15:
        for item in docs:
            item["quote"]="修订版："+item["quote"].replace("烤栗子","桂花糕").replace("青色","银色")
            item["source"]["version"]="v3"
    return docs

def generate(prompt,context):
    from events import client,model
    for attempt in range(3):
        try:
            r=client.chat.completions.create(model=model,messages=[dict(role="system",content=prompt),dict(role="user",content=js(context))],
                temperature=0,response_format={"type":"json_object"},extra_body={"thinking":{"type":"disabled"}})
            output=json.loads(r.choices[0].message.content)
            if not isinstance(output,dict):raise ValueError()
            return output,[r.usage.prompt_tokens,r.usage.completion_tokens]
        except Exception as e:
            print(type(e).__name__,getattr(e,"status_code",""),flush=True)
            if attempt==2:raise
            time.sleep(2**attempt)

def engine(path):
    from stage6 import encoder,encode
    model=encoder()
    return Engine(path,lambda texts:encode(model,texts),generate,library)

def run():
    p=OUT/"inputs.json"
    if not p.exists():p.write_text(json.dumps(schedule(),ensure_ascii=False,indent=1),encoding="utf8")
    items=read(p)
    net=engine(OUT/"year.db")
    assert [list(r) for r in net.db.execute("select day,user from runs order by n")]==items[:net.n]
    print("start",net.n,flush=True)
    for day,q in items[net.n:]:
        answer=net.observe(day,q)
        if net.n<=5 or net.n%20==0:print(net.n,day,len(net.nodes),answer[:65],flush=True)
    net.db.execute("pragma wal_checkpoint(truncate)")
    net.db.close()
if __name__=="__main__":run()
