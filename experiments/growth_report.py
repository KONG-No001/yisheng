"""重建每一天的有效节点，检查时间与证据，再输出可读报告。"""
import json
from collections import Counter,defaultdict
from pathlib import Path

root=Path(__file__).resolve().parent
rows=json.loads((root/"growth.json").read_text(encoding="utf8"))
original=json.loads((root/"month-result.json").read_text(encoding="utf8"))
nodes={}
active=set()
topics=defaultdict(list)
edges=[]
table=[]
details=[]
for n,r in enumerate(rows,1):
    d=r["day"]
    assert d==f"D{n:02}" and set(r["expanded"])<=active
    assert set(r["seeds"])<=set(r["expanded"])
    e=r["added"][0]
    assert (e["quote"],e["reply"])==(original[n-1]["user"],original[n-1]["reply"])
    topics[e["topics"][0]].append(d)
    for m in r["added"]:
        assert m["id"] not in nodes
        nodes[m["id"]]=m
        active.add(m["id"])
        if m["id"][0] in "SC":assert m["quote"] in e["quote"]
        if m["id"].startswith("R"):
            assert d in m["sources"] and len(m["sources"])>=2
            assert all(x in nodes and x.startswith("D") for x in m["sources"])
    for a,rel,b in r["edges"]:
        assert a in nodes and b in nodes
        if rel=="替代" or (rel=="澄清" and b.startswith("R")):active.discard(b)
        edges.append((a,rel,b))
    assert active==set(r["active"]) and set(r["states"].values())<=active
    c=Counter(k[0] for k in active)
    table.append(f'| {d} | {e["topics"][0]} | {c["D"]} | {c["R"]} | {c["S"]} | {c["C"]} | {len(edges)} |')
    pred=r["prediction"]
    details.extend([f'## {d} · {e["topics"][0]}','','**用户**　'+e["quote"],'','**回放时的新回答**　'+pred["reply"],'','**历史原回答**　'+e["reply"],'',
        '直接召回　'+('、'.join(f'{k} ({s})' for k,s in r["seeds"].items()) or '无'),'',
        '展开后可见　'+('、'.join(r["expanded"]) or '无'),'','模型自报引用　'+('、'.join(pred["used"]) or '无'),''])
    for m in r["added"]:
        details.extend(['- **'+m["id"]+'**　'+m.get("key","")+' '+m["text"]])
    details+=['','关系变化　'+('，'.join(f'{a} → {b}（{rel}）' for a,rel,b in r["edges"]) or '无'),'']
header=['# 30 天逐日记忆回放','','D 是事件，R 是跨日推断，S 是最后登记的状态，C 是用户澄清。表中节点只计当日结束时仍有效的版本，关系数包含历史版本。编号代表记录日。','',
'每轮先对当日用户消息做 BGE 检索，最多取 3 条事件、1 条理解，再沿依据、话题时间线、澄清和状态展开。DeepSeek 依据这些旧资料独立试答。随后按固定的原始问答写入，试答不回写。当天的主题、归纳与状态分别判断。未引入性格、遗忘和额外打分权重。','',
'程序检查了原问答一致性、检索仅含过去的有效节点、关联端点、归纳来源、状态与澄清引文及版本切换。结构检查不保证语义正确。自报引用不代表模型确实依赖该节点。','',
'| 日期 | 主题 | 事件 | 理解 | 状态 | 澄清 | 累计关系 |','|---|---|---:|---:|---:|---:|---:|']
for title,lines in [('时间线',[k+'　'+' → '.join(v) for k,v in topics.items() if len(v)>1]),('月末有效理解与澄清',[k+'　'+m['text']+'（'+'、'.join(m.get('sources',[m.get('day','')]))+'）' for k,m in nodes.items() if k in active and k[0] in 'RC']),('最后登记的状态（可能已过期）',[k+'　'+m['key']+'　'+m['text'] for k,m in nodes.items() if k in active and k.startswith('S')])]:
    table+=['','## '+title,'']+['- '+x for x in lines]
replay=[]
if (root/'growth-replay.json').exists() and len(rows)==30:
    replay=['## 第 30 天的补充实验','','冻结第 29 天结束时的网络。沿共同来源反查额外经历，已退役推断只能用于找到原话。附加证据会增加输入量，每种条件一次。','']
    for test in json.loads((root/'growth-replay.json').read_text(encoding='utf8')):
        replay.extend(['**'+test['snapshot']+'**','','用户　'+test['user'],'','常规检索　'+test['before']['reply'],'',
                       '反查补回　'+'、'.join(test['additional']),'','反查后　'+test['after']['reply'],''])
(root/'growth-report.md').write_text('\n'.join(header+table+['']+replay+details),encoding='utf8')
print(len(rows),len(nodes),c,len(edges),len(topics))
