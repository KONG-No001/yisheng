"""python experiments/revise.py   用虚构新对话修正已有理解，并验证后续引用。"""
import json
from events import root, ask, model
from links import expand
from sentence_transformers import SentenceTransformer

# 两个独立实验，均从同一份旧记忆开始。
cases = {
    "澄清过去": "上周三方案改来改去那次，我说好多了，是因为终于把话说出来了。不是因为你回得短，也不是因为你说我白忙了。",
    "仅限当下": "今天我累得不想说话，先让我安静一会儿吧，就今天这样。",
}
question = "上周三方案反复改的那回，我后来为什么感觉好些了？"
rule = """评估新用户原话是否要求修正已有推断。事件是历史记录，推断可能出错。
只修改新证据直接纠正或限定的具体主张。区分后来澄清过去与今天临时改变意愿。
不把今天的例外倒推回过去，不因相似就修改。保留未受影响的事实，区分反馈先后和原因。
对每个推断返回一次判断。返回 JSON {"decisions":[{"id":"推断编号","action":"keep 或 revise",
"reason":"用一句话说明新证据影响了哪个主张或为何无关","text":"仅 revise 时给出修订后的完整独立表述",
"limit":"仅 revise 时填写推断边界","quote":"仅 revise 时从新消息逐字引用依据"}]}。"""


def revise(old, events, statement):
    scope = ask('只判断新消息是否明确回指并纠正了先前的事实或解释。单纯描述当下状态、重复经历或提出新要求均为 false。返回 JSON {"corrects_past":true或false,"reason":"原话依据"}',statement)
    if scope["corrects_past"] is not True:
        return dict(new_event=dict(id="E6", source=["用户："+statement], summary="用户说："+statement),
                    scope=scope, decisions=[dict(id=m["id"],action="keep",reason=scope["reason"]) for m in old],
                    active=old, archive=[])
    payload = dict(events=events, interpretations=old, user=statement)
    choices = ask(rule+"修改时保留原话中的主体和否定范围，不将对具体言行的否定推广到整类行为。", json.dumps(payload, ensure_ascii=False))["decisions"]
    decisions = {c["id"]: c for c in choices}
    if len(choices) != len(old) or set(decisions) != {m["id"] for m in old}:
        raise ValueError("必须逐条评估已有推断")
    active, archive = [], []
    for m in old:
        c = decisions[m["id"]]
        if c["action"] == "keep":
            active.append(m)
            continue
        if c["action"] != "revise" or not c["quote"].strip() or c["quote"] not in statement:
            raise ValueError("修正需要有效的原话证据")
        updated = dict(m, id=m["id"]+"_v2", replaces=m["id"], text=c["text"],
                       limit=c["limit"], evidence=m["evidence"]+[dict(id="E6", quote=c["quote"])])
        active.append(updated)
        archive.append(dict(m, replaced_by=updated["id"]))
    return dict(new_event=dict(id="E6",source=["用户："+statement],summary="用户说："+statement),
                scope=scope, decisions=choices, active=active, archive=archive)


def probe(events, memories, encoder):
    items = {m["id"]:m for m in events+memories}
    texts = [m.get("summary") or m["text"] for m in items.values()]
    v = encoder.encode([question]+texts,normalize_embeddings=True,show_progress_bar=False)
    scores = v[1:] @ v[0]
    ids = list(items)
    ranking = {ids[i]:round(float(scores[i]),4) for i in scores.argsort()[::-1]}
    selected = list(ranking)[:3] + list(expand(ranking, memories))
    # 展开命中推断的原始证据，包括后来的澄清；不注入旧版本。
    for mid in selected.copy():
        for ref in items[mid].get("evidence",[]):
            if ref["id"] not in selected:
                selected.append(ref["id"])
    reply = ask('你是历史中的助手，正在回复同一用户。用户原话中的“我”是用户、“你”是助手。回复中用“我”指助手、“你”指用户。只据材料回答，原话优先于推断，区分先后与因果。返回 JSON {"answer":"自然回答","used":["引用编号"]}。',
                json.dumps(dict(history=[items[k] for k in selected],user=question),ensure_ascii=False))
    return dict(ranking=ranking, injected=selected, reply=reply)


if __name__ == "__main__":
    data = json.loads((root/"events-result.json").read_text(encoding="utf-8"))
    old = json.loads((root/"derived-E1.json").read_text(encoding="utf-8"))["memories"]
    events = data["events"]
    local = root/".bge-small-zh"
    encoder = SentenceTransformer(str(local) if local.exists() else data["encoder"],device="cpu")
    results = {label:revise(old,events,msg) for label,msg in cases.items()}
    test = results["澄清过去"]
    bank = events + [test["new_event"]]
    probes = {"原始记忆":probe(events,old,encoder),
              "只追加澄清":probe(bank,old,encoder),
              "追加澄清并修正":probe(bank,test["active"],encoder)}
    out = dict(model=model,encoder=data["encoder"],cases=results,question=question,probes=probes)
    (root/"revision-result.json").write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
    for label,r in results.items():
        print(label,[(c["id"],c["action"],c.get("text","")) for c in r["decisions"]])
    print(probes)
