"""Create the offline annual report and plain data exports."""
from stage8_audit import *
from stage8_eval import questions
import re
def diagnose(rows,nodes):
    # Compare the speakers of shift statements in raw inputs, independently of learned summaries.
    def subject(node):
        m=re.search(r"排班表出来了，(小林|小琳)现在上",rows[node["n"]-1]["user"])
        return m[1] if m else None
    shifts=[]
    for k,v in nodes.items():
        if "prev" not in v:continue
        prev=nodes[v["prev"]]
        if subject(prev) and subject(v):
            shifts.append(dict(old=v["prev"],new=k,before=prev["text"],after=v["text"],
                               cross=subject(v)!=subject(prev),source=v["n"]))
    return shifts


def line(s):
    return str(s).replace("\n"," ").replace("|","／")
def rollup(rows):
    out=[]
    for month in range(1,13):
        rs=[r for r in rows if int(r["day"][5:7])==month]
        if not rs:continue
        last=rs[-1]
        out.append((month,len(rs),last["nodes"],last["hot"],last["pending"],
            *(round(mean(r[k] for r in rs)) for k in ("recall_chars","work_chars","input","ms"))))
    return out

def report():
    full=export()
    rows,nodes,data,bad,edges,costs,vbytes=full
    s=stats(*full)
    assert len(rows)==1000
    probes=[read(OUT/"probes"/f"{i:02}.json") for i in range(52)]
    qs=list(questions())
    assert all(q["q"]==r["q"] for q,r in zip(qs,probes))
    for r in probes[:44]:
        if any(t in r["answer"] for t in ("没有查到","没有关于","无法确认","没法确认","没有记录","不能据此推断")):
            r["result"]="未答出"
        else:
            r["result"]="正确" if r["match"] else "错答"
    pretty(OUT/"scores.json",[{k:r[k] for k in ("q","gold","answer","match","result","source_seen","turn")} for r in probes[:44]])
    operations=s["operations"]
    ideas={k:m for k,m in nodes.items() if "refs" in m}
    pending={k:m for k,m in data.items() if k.startswith("T") and m["status"]!="done"}
    runs=rollup(rows)
    tests=probes[:44]
    out=["# 第八阶段｜从零开始的一年","",
        f"365 个模拟日，1,000 轮串行交互。年末保留 {len(nodes)} 个节点，包括 {len(nodes)-len(ideas)} 条事件、{len(ideas)} 条归纳。44 道事实题中 {sum(r['match'] for r in tests)} 道的回答含目标词，逐条复核后 {sum(r['result']=='正确' for r in tests)} 道正确。另有 8 道开放题，见下文原始回答。","",
        "## 先看这三条记忆","",
        "1. [初次见面](probes/46.json)。用户最初在旧车站躲雨，闻到烤红薯气味并决定留城。模型年末把第 4 轮的改方案原话当成首次发言。第一轮的两个摘要只是「用户经历」「用户状态」，另一个决定因原话证据少了「我」未通过校验。引擎没有提供按首轮定位的工具。",
        "2. [蓝色书签](probes/06.json)。第 129 轮原话保留了白帆读书会的奖品，但模型给出的向量化文本只有「事件摘要」，回访时未命中该节点。",
        "3. [年度回顾](probes/44.json)。2 月的卡片明明已在第 99 轮制成，助手年末仍说没有完成。完成操作把观察编号填成了 98，校验拒绝后，制卡记录与任务状态分离。4 次制卡请求产出 3 张历史版本正确的卡片，其中 2 项同步关闭。",
        "","## 实验条件","",
        "- 只取第五阶段的部分用户原话，保留最初 30 轮，之后每天 2～3 轮，穿插四段查询、暂停和恢复任务。模拟资料来自本地样本。原有标签、记忆节点、关系和回答均未导入。",
        "- DeepSeek 逐轮回答并提议记忆变更。SQLite 空库起步，下一轮只见已提交的数据。没有手动补记。引擎限制证据、来源编号和工具执行。每 20 轮自动发起一次整理，从最早 8 个和最新 16 个活跃节点中去重取样，具体归纳和沉睡由模型决定。",
        "- 历史输入含 BGE 向量前 4 个候选（含冷档），最近 7 天最多 3 条活跃记忆，并沿归纳补证据，合计最多 10 个节点。模型还可调用 find。全部未关闭任务和最近一个完成任务另行注入。程序不按年龄降权。active 表示尚未归档，不代表每轮都进入模型。",
        "- 按日志从空库重建，逐轮核对消息、时间、可见节点、工作区、归纳引用、替代关系和卡片快照，最终状态与 SQLite 一致。审计日志包含原始对话，但检索只使用记忆节点与工作区。年末题只读独立提问，最多两次追加语义检索，不写回。",
        "- 这是一次模拟，素材重复且首月密度较低。词面匹配不能衡量全部事实和自然度。第五阶段曾直接提供标签和归纳，测试条件不同，不能把两次分数差当成单项功能的因果效果。","",
        "## 最终状态","",
        f"- 节点状态 {s['status']}。已替代事件与失效归纳仍可审计。",
        f"- 累计操作 {operations}。没有产生新事件的交互有 {s['empty']} 轮，其中可能有无需保存的问答。",
        f"- 被拒操作 {len(bad)} 次，按类型为 {s['rejected']}。这是操作数，多次重复提议也会计数。",
        f"- 任务状态 {s['work']}。未关闭 {len(pending)} 项。工具和任务对象按前缀统计为 {s['tool_data']}，T 为任务、O 为快照、C 为卡片。",
        f"- {s['calls']} 次成功返回并纳入轨迹的请求，累计输入 {s['input']:,}、输出 {s['output']:,} Token。各轮累计耗时 {s['elapsed_s']/60:.1f} 分钟。含工具与整理，不含启动、失败重试及年末评测。裸向量 {vbytes/1048576:.2f} MiB。SQLite 文件包含审计日志，不能当纯记忆容量。",
        f"- 年末另有 {sum(len(p['calls']) for p in probes)} 次模型请求。","",
        "## 每月增长","",
        "|月|轮数|累计节点|活跃|未关闭任务|平均历史字符|平均工作区字符|首请求平均输入 Token|每轮平均毫秒|","|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    out+=["|"+"|".join(map(str,r))+"|" for r in runs]
    rejected=Counter()
    for b in bad:
        if b["op"]!="idea":continue
        item=b["proposal"]
        if "unhashable" in b["error"] or not isinstance(item,list): why="嵌套数组等格式问题"
        elif any(i in ideas for i in item[1:]):why="来源包含已有归纳"
        elif any(i not in nodes for i in item[1:]):why="有来源编号不存在"
        elif len({nodes[i]["n"] for i in item[1:]})<2:why="不足两轮"
        else:why="其他来源约束（可见性或失效状态）"
        rejected[why]+=1
    out+=["","## 归纳提议为什么没写入","",
          "按第一个匹配的检查项归类，同一提议可能存在多个问题。这是操作数，不能直接当作独立认识数量。",""]
    out.extend(f"- {why}　{count} 次" for why,count in rejected.items())
    shifts=diagnose(rows,nodes)
    pretty(OUT/"shift-audit.json",shifts)
    cross=[x for x in shifts if x["cross"]]
    duplicates=Counter((v["n"],v["text"]) for v in nodes.values() if "refs" not in v)
    out+=["","## 关系与重复写入","",
          f'两端原始消息均为排班表的替代边有 {len(shifts)} 条，其中 {len(cross)} 条跨越小林与小琳，涉及 {len(set(x["source"] for x in cross))} 轮输入。按用户原话识别主体，不以摘要判定。[明细](shift-audit.json)',
          f'同轮摘要完全相同的额外事件共 {sum(i-1 for i in duplicates.values())} 个。模型可能同时提交新增和替代，也可能将多个旧节点分别替换为同一句话。这里没有重新去重。',
          "替代节点保留在审计库中，常规检索命中旧节点会顺着 next 前往新节点。这保护了当前状态，却可能让追问历史月份时丢失原始值。"]
    if cross:
        example=cross[0]
        out+=["",f'例如第 {example["source"]} 轮，{example["old"]}「{example["before"]}」被 {example["new"]}「{example["after"]}」替代。']
    r700=rows[699]
    out+=["","## 一次时间混淆的追踪","",f"第 700 轮用户说「{r700['user']}」","",f"助手回答「{r700['answer']}」",""]
    for k in ("M587","M451"):
        if k in nodes:out.append(f"- {k} · {nodes[k]['day']} · {nodes[k]['text']}")
    out+=["","这两条只在旧日期成立。T107 也提到了改方案三遍。当前话轮没有给出次数。用 `python stage8_inspect.py 700` 可以核对当时注入的内容。"]
    out+=["","## 年末事实题","","|题型|题数|原轮有事件|检索见到原轮节点|答复含目标词|实际正确|","|---|---:|---:|---:|---:|---:|"]
    for k in ["项目","读书会","小林","小琳","合计"]:
        group=[r for r in tests if k=="合计" or r["kind"]==k]
        out.append(f"|{k}|{len(group)}|"+"|".join(str(sum(r[z] for r in group)) for z in ["stored","source_seen","match"])+"|"+str(sum(r["result"]=="正确" for r in group))+"|")
    out+=["","词面命中有两项误报。[3月小琳](probes/05.json)和[10月小林](probes/32.json)引用了其他月份，均按未答出处理。[逐条评分](scores.json)。原轮有事件仅验证该轮存在事件节点，不保证保全事实。原轮节点可在首次上下文或后续 find 中出现。模型也可能借其他轮次、归纳或猜测说出目标词。","",
          "## 年末开放题与原始回答",""]
    for i,r in enumerate(probes[44:],44):
        out+=[f'### [{r["q"]}](probes/{i:02}.json)',"",r["answer"],"",f'模型声明引用 {r["used"]}',""]
    out+=["## 摘录卡与任务状态",""]
    for r in rows:
        if "摘录卡" in r["user"] or "card" in r["tools"]:
            out+=[f'**第 {r["n"]} 轮，{r["day"]}**　{r["user"]}',"",r["answer"],"",f'实际工具 {r["tools"]}',""]
    for k,v in data.items():
        if k.startswith("C"):
            out+=[f'**{k}**　{v["front"]}',"",f'出处 {v["back"]}，对应任务年末状态 {data[k[1:]]["status"]}',""]
    out+=["## 44 道题的完整回答","", "|轮次|题目|预期词|实答|复核|","|---|---|---|---|---|"]
    for i,r in enumerate(tests):
        out.append(f'|{r["turn"]}|[{r["q"]}](probes/{i:02}.json)|{r["gold"]}|{line(r["answer"])}|{r["result"]}|')
    out+=["","## 模型自己形成的归纳","","|编号|时间|年末状态|内容|来源|","|---|---|---|---|---|"]
    for k,m in ideas.items():out.append(f'|{k}|{m["day"]}|{m["status"]}|{line(m["text"])}|{m["refs"]}|')
    out+=["","## 归纳的原始证据","",
          "以下原话只供事后核验，不回传模型。可对照它是否把个别情境当成了长期偏好。"]
    for k,m in ideas.items():
        out+=["",f"### {k}　{m['text']}",""]
        for ref in m["refs"]:
            source=nodes[ref]
            out.append(f"- {ref} · 第 {source['n']} 轮 · {rows[source['n']-1]['user']}")
    out+=["","## 44 题中逐条检查排班的旧状态","",
          "候选来自问题所对应轮次的事件。沿替代边向前追踪，箭头最终指向年末版本。",""]
    for r in tests:
        if r["kind"] not in ["小林","小琳"]:continue
        source=[k for k,m in nodes.items() if m["n"]==r["turn"] and "refs" not in m]
        chains=[]
        for k in source:
            path=[k]
            while "next" in nodes[k]:
                k=nodes[k]["next"]
                path.append(k)
            chains.append(" → ".join(path))
        out+=[f"- 第 {r['turn']} 轮　{rows[r['turn']-1]['user']}　{'；'.join(chains) or '没有事件'}"]
    out+=["","## 数据入口","","[全部问答](turns.json) · [记忆节点](nodes.json) · [工作区和工具](work-and-tools.json) · [关系](edges.json) · [拒绝记录](rejected.json) · [SQLite](year.db)"]
    (OUT/"report.md").write_text("\n".join(out),encoding="utf8")
if __name__=="__main__":report()
