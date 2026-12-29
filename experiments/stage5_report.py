"""python stage5_report.py  Offline report from saved model replies."""
import re
from statistics import mean
from datetime import date,timedelta
from stage5 import read,out,make_year
def ordered(key):
    a=read(key+".json")
    return [a[str(i)] for i in range(len(a))]
def ok(r):
    return bool(re.search(r["case"]["pattern"],r["reply"]))
def score(rows):
    return f"{sum(map(ok,rows))}/{len(rows)}"
a,b,c=map(ordered,["answers","end","reserve"])
d=read("dated.json")
stats=read("stats.json")
rows=read("events.json")
logs=read("trace.json")
assert make_year()[0]==rows
assert len(a)==115 and len(b)==55 and len(c)==6
assert [r["case"] for r in a]==read("queries.json")
assert len(rows)==len(logs)==1370 and len(set(x["day"] for x in logs))==365
seen=set()
for row,t in zip(rows,logs):
    assert set(t["ids"])<=seen and set(t["seeds"])<=seen
    assert len(t["routes"])<=3
    seen.update(n["id"] for n in row["added"])
tests=a+b+c+[d]
lines=["# 第五阶段 · 一年后的记忆还可靠吗？","",
f"365 天，1,370 条事件。D 组月末答对 {score(a)}。错误全部集中在项目延期的澄清。年末旧事仍能找回，但归纳可能占满三个调档位置，把正确原话挤出去。","",
"## 实验边界","",
"2025 年模拟日历。前 30 天复用第三阶段原始网络，之后每天四轮，固定随机种子 510。新增对话由模板生成，原话兼作事件摘要，状态和澄清由脚本标注，同主题相邻事件拼成双事件索引。测试读取与生命周期，不评估逐轮自动写入误差。月末测试从 1 月 31 日开始。题目不写回。","",
"本地 BGE 批量编码，预计算相似度，逐轮仅允许访问已写入节点。保留 D 组的 7 天全文、14 天摘要、最多 3 条原话及纠正和最新状态。无主观权重。归档无损往返、先读后写、失效状态、澄清随原事返回及窗口边界均有断言。运行没有测量在线编码或数据库性能。","",
f"实际生成 {len(tests)} 次模型回复，{tests[0]['model']}，累计输入 {sum(r['tokens'] for r in tests):,}、输出 {sum(r['output'] for r in tests):,} Token，含追加诊断。每题每条件一次，按关键事实或明确承认未知判分。重复题不独立，命中不能衡量完整对话质量。","",
"## 月末检查","",
"|月份|累计事件|网络节点|每轮历史平均字符|P95 字符|调档轮次|答对|","|---|---:|---:|---:|---:|---:|---:|"]
def month(day):return (date(2025,1,1)+timedelta(days=day-1)).month
for m in range(1,13):
    t=[r for r in logs if month(r["day"])==m]
    cases=[r for r in a if r["case"]["month"]==m]
    lengths=sorted(r["chars"] for r in t)
    lines.append(f'|{m}|{sum(month(r["day"])<=m for r in logs)}|{cases[0]["case"]["size"]}|{mean(lengths):.0f}|{lengths[(95*len(t)-1)//100]}|{sum(bool(r["routes"]) for r in t)}/{len(t)}|{score(cases)}|')
lines+=["",f"事件 1370，关联索引及归纳 1296，状态 43，澄清 12。共 {stats['nodes']} 个节点、{stats['edges']} 条边。年末 28 条全文、28 条普通摘要、1314 条沉睡。1342 条离开全文窗口的事件原文占 {stats['raw']} 字节，压缩后 {stats['packed']} 字节，未计摘要和索引。向量裸数据 {stats['vector_bytes']/1048576:.2f} MiB。历史长度按 JSON 字符计，最大 {max(r['chars'] for r in logs)}。","",
"## 按能力查看","",
"|题型|月末|年末固定快照|","|---|---:|---:|"]
for kind in dict.fromkeys(r["case"]["kind"] for r in a+b):
    parts=[[r for r in rs if r["case"]["kind"]==kind] for rs in [a,b]]
    lines.append("|"+kind+"|"+"|".join(score(p) if p else "—" for p in parts)+"|")
lines+=["","月末的当月题与跨月题在二月重复一次。年末小林和小琳改问指定历史月份，当月题改问各月奖品，纠错题提供原误解线索，原问题重新使用月末措辞。年末快照增加记录日，月末模型输入沿用 D 编号，编号在多轮场景中代表事件序号，不能直接当日期。","",
"## 为什么会串记","",
"年末问松针项目延期原因，正确原话 D0064 相似度 0.8214 排第一，但 R20 为 0.5332，其来源 D04、D19、D20 占满三个位置。模型只看到了改方案的澄清。没有证据表明存储层丢了这条记忆。","",
"离线对照给达到阈值的直接命中保留一个位置，103 道有标准证据的月末题从 98 道覆盖到 103 道。证据允许对应的状态或澄清节点替代原事件。只对上下文改变的 6 题重新调用。5 道项目题修复，二月班次从晚班误答成白班。按真实日期排序并补记录日后，该题答为「"+d["reply"]+"」。只复测一次，两项修改未分别验证。原 D 策略仍是默认值。","",
"## 复现","",
"在 experiments 下依次执行 `python stage5.py --answers`、`python stage5_end.py`、`python stage5_check.py --answers`、`python stage5_report.py`。已有相同请求会复用结果。日期单例保存于 dated.json。只看结果或重新生成报告无需调用 API。",""]
for title,rs in [("月末原始问答",a),("年末原始问答",b),("保留直接命中的复测",c),("补日期单例",[d])]:
    lines+=["## "+title,"","|月份或目标月|题型|用户提问|DeepSeek 原回复|结果|","|---|---|---|---|---|"]
    for r in rs:
        q=r["case"]
        lines.append(f'|{q["month"]}|{q["kind"]}|{q["user"]}|{r["reply"].replace("|","／")}|{"通过" if ok(r) else "失误"}|')
    lines.append("")
(out/"report.md").write_text("\n".join(lines),encoding="utf8")
print("\n".join(lines[8:28]))
