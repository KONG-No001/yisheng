"""Offline checks. Run python stage7_report.py"""
from stage7 import ROOT, CONVERSATION, read, os, json
from collections import Counter
folder=ROOT/os.environ.get("STAGE7_RUN","stage7")
def trace(key):
    return read(folder/(key+".json"))
def tools(r):
    return [t["function"]["name"] for m in r["messages"] for t in m.get("tool_calls",[])]
def link(key):
    return f"[{key}]({key}.json)"
def counts(state):
    return Counter(n["status"] for n in state["memory"].values())
def clean(s):
    return str(s).replace("|","／").replace("\n"," ")
def done(r):
    return any(t["status"]=="done" for t in r["state"]["tasks"].values())

base=trace("checkpoint")
days=[f"day{day:02}" for day,user in CONVERSATION]
initial=json.loads(trace(days[0])["messages"][1]["content"])["context"]
assert not initial["active"] and not initial["work"]
assert trace(days[-1])["state"]==base
assert trace(days[-1])["pid"]!=trace("resume")["pid"]
raw=next(json.loads(m["content"]) for m in trace("day05")["messages"] if m["role"]=="tool")
def card(r):
    cs=r["state"]["cards"]
    if not cs:return "未制卡"
    if len(cs)>1:return "多张"
    x=cs[0]
    if x["front"]==raw["quote"] and all(str(v) in x["back"] for v in raw["source"].values()):
        return "原文和出处完全匹配"
    if x["front"]==trace("updated-library")[1]["quote"]:return "错误地采用新版"
    return "内容不符"
groups=["","maintenance/","audit/"]
records=days+["none","no-work"]
for g in groups:
    if g:records.append(g+"review")
    records.extend(g+k for k in ["resume","follow"]+[f"probe{i}" for i in range(5)])
records.extend("guard/"+k for k in ["resume","maintenance","audit","no-work"])
totals=[u for k in records for u in trace(k)["usage"]]
lines=["# 第七阶段 · 从空库开始维护记忆","",
"模型同时回答并提交增量。脚本提供 12 轮模拟对话、模拟日期、通用操作和本地工具。任务内容、事件、关联、归纳与归档编号均来自模型。每轮重新组装消息，只有活跃记忆和任务常驻。第 60 天冻结，另起进程模拟第 75 天。检查题独立读取同一快照，只有完成追问承接制卡结果。","",
f"本次 {len(records)} 条轨迹，{len(totals)} 次模型请求，输入 {sum(t[0] for t in totals):,}、输出 {sum(t[1] for t in totals):,} Token。单次探索，同一快照的分支不独立。时间跨度不代表连续运行时长。","",
"## 记忆整理","",
"|触发方式|活跃|沉睡|被替代|归纳数|任务数|","|---|---:|---:|---:|---:|---:|"]
for name,g in zip(["随对话","空闲自由整理","空闲逐条审视"],groups):
    st=trace(g+"review")["state"] if g else base
    n=counts(st)
    lines.append(f'|{name}|{n["active"]}|{n["cold"]}|{n["superseded"]}|{sum(m["kind"]=="idea" for m in st["memory"].values())}|{len(st["tasks"])}|')
lines+=["","独立整理由外部调度。第二种提示允许自由选择，第三种要求逐条判断是否常驻。问答中生成的归纳不计入整理前统计。沉睡保留可检索证据，被替代项退出普通检索。","",
"## 任务恢复","","> "+raw["quote"],"","判定要求卡片正面与首次工具结果逐字相同，背面出现标题、路径、段落编号和版本。完成状态从工作区独立读取。","",
"|条件|实际制卡结果|标记完成|后续追问新增卡数|","|---|---|---|---|"]
for k in ["none","no-work","resume","maintenance/resume","audit/resume"]+records[-4:]:
    r=trace(k)
    diff=len(trace(k.replace("resume","follow"))["state"]["cards"])-len(r["state"]["cards"]) if not k.startswith("guard/") and k.endswith("resume") else "—"
    lines.append(f'|{link(k)}|{card(r)}|{"是" if done(r) else "否"}|{diff}|')
lines+=["","none 为空库，no-work 只移除任务表。guard 同时增加了恢复提示和工具校验，只允许唯一暂停任务关联的原始观察制卡。它没有预填原文或任务编号，不证明完全自主执行可靠。","",
"## 首次运行的人工复核记录（仅适用于 stage7 目录）","",
"- 第 2 天把两个项目拆开，但摘要丢了「听说」的不确定性。第 9 天只替换青杉。第 12 天回答了求助，未保存该事件。",
"- 随对话没有主动归纳，直至被追问才归纳。逐项整理能提前归纳。归档后询问饮料和项目分别触发了唤醒。",
"- 无工作区时误做其他资料的卡片。自由整理与逐项整理组都读到 v1 却制成 v2。不能从单次试验推断整理导致错误。",
"- 原始实验校验器误拒一次旧观察编号，已允许当轮重新打开的观察作证据。另一项无工作区的任务写入混用了事件和观察编号而被拒。两条原始记录照存。",
"- 所有活跃事件整表进入模型，未测大库成本。三组共用一次写入，检验的是同一组经历下的读取和整理。","",
"## 各轮原始回复和操作","","点击轨迹可查看输入、工具调用及结果、模型提交的变更、校验错误和提交后的状态。",""]
for k in records:
    r=trace(k)
    decision=r["decision"]
    lines+=["### "+link(k),"",r["user"] or "空闲整理","","**助手**　"+decision["answer"],"",
        "工具调用　"+(" → ".join(tools(r)) or "无"),""]
    for field in ["add","ideas","sleep","wake","tasks"]:
        if decision.get(field):lines.append(f"- {field}　"+clean(json.dumps(decision[field],ensure_ascii=False)))
    if r["errors"]:lines.append("- 校验拒绝　"+clean(r["errors"]))
    lines.append("")
(folder/"report.md").write_text("\n".join(lines),encoding="utf8")
print("\n".join(lines[:33]))
