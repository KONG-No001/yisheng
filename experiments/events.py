"""运行 python experiments/events.py，依赖 openai、sentence-transformers。"""
import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from settings import client, model

root = Path(__file__).resolve().parent
dialogue = """01 周一 用户：今天工作挺累的，不想说话。
02 助手：好，你先歇着，不用回我。
03 用户：嗯，这样就好。
04 用户：对了，周六帮我记得带相机去湖边拍鸟。
05 助手：好，周六去湖边拍鸟要带相机。
06 周三 用户：今天加班累死了，方案改三次又改回原版。
07 助手：要我帮你安排明天的工作吗？
08 用户：别安排，我只想吐槽，你先听着。
09 助手：来回折腾，感觉白忙了一场吧。
10 用户：对，说出来好多了。
11 周五 用户：工作压得我喘不过气，快交稿了，帮我排个先后。
12 助手：先核对数据，再改排版。
13 用户：好，这样就清楚了。
14 周日 用户：小林说他上班太累，今晚不想跟人讲话。
15 助手：知道了。"""
queries = ["今天被工作耗空了。","上回我累得连开口都不想时，你怎么回我的？","之前方案改来改去那次，我想让你怎么做？","临交稿那回，你建议我先做什么？","上次谁说晚上不想跟人讲话？","今天上班累坏了，但我现在想让你帮我排一下任务。","我上次去海边吃了什么？"]

def ask(rule, user):
    r = client.chat.completions.create(model=model, messages=[dict(role="system",content=rule),dict(role="user",content=user)],response_format={"type":"json_object"},extra_body={"thinking":{"type":"disabled"}})
    return json.loads(r.choices[0].message.content)

if __name__ == "__main__":
    events = ask('按经历切分这段虚构对话，同一件事的起因、互动、反馈放一起，话题改变则另起。保留主体、临时意愿、否定和计划，勿推断长期偏好。输出 JSON {"events":[{"lines":[1,2],"summary":"完整自然语言事件摘要"}]}，每行归属一次。',dialogue)["events"]
    assert sorted(i for e in events for i in e["lines"]) == list(range(1,16))
    for i,e in enumerate(events,1):
        e["id"]=f"E{i}"
        e["source"]=[dialogue.splitlines()[n-1] for n in e["lines"]]
        print(e["id"],e["summary"],flush=True)
    from sentence_transformers import SentenceTransformer
    local=root/".bge-small-zh"
    encoder=SentenceTransformer(str(local) if local.exists() else "BAAI/bge-small-zh-v1.5",device="cpu")
    v=encoder.encode([e["summary"] for e in events]+queries,normalize_embeddings=True)
    scores=v[len(events):] @ v[:len(events)].T
    def answer(pair):
        q,row=pair
        order=row.argsort()[::-1]
        candidates=[events[i] for i in order[:3]]
        reply=ask('根据候选历史和用户最新消息自然回复。候选可能都无关，历史状态只代表当时，当前明确意愿优先。勿捏造。返回 JSON {"used":["实际参考的事件编号，无则空数组"],"answer":"给用户的回复"}。',json.dumps(dict(history=candidates,user=q),ensure_ascii=False))
        return dict(query=q,ranking={events[i]["id"]:round(float(row[i]),4) for i in order},**reply)
    with ThreadPoolExecutor(3) as pool:
        tests=list(pool.map(answer,zip(queries,scores)))
    data=dict(model=model,encoder="BAAI/bge-small-zh-v1.5",dialogue=dialogue,events=events,tests=tests)
    (root/"events-result.json").write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    for t in tests: print(t)
