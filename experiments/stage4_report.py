"""python stage4_report.py  只读本地实验结果，检查回放并生成报告。"""
from stage4 import root, groups, replay, json, dump, zlib

data = json.loads((root/"stage4-results.json").read_text(encoding="utf8"))
expected = replay()
assert len(data)==len(expected)==120
for rec, exp in zip(data,expected):
    assert rec["reply"] and all(rec[k]==v for k,v in exp.items())
    ids = {n["id"] for n in rec["history"]}
    d = int(rec["day"][1:])
    assert all(int(k[1:3]) < d for k in ids)
    if d>20:
        assert "R19" not in ids
        if ids & {"D04","D19"}:
            assert "C20" in ids
    if rec["group"] == groups[1]:
        assert not rec["routes"]
        assert all(d-int(n["id"][1:])<=14 and ("quote" in n)==(d-int(n["id"][1:])<=7)
                   for n in rec["history"] if n["id"].startswith("D"))
    if rec["group"] == groups[3]:
        assert len(rec["routes"])<=3 and not any(k.startswith("R") for k in ids)
assert "D01" in data[28*4-1]["routes"] and "D07" in data[-1]["routes"]
folder = root/"stage4-archive"
raw = packed = summaries = 0
index = json.loads((folder/"index.json").read_text(encoding="utf8"))
for i in range(1,24):
    k = f"D{i:02}"
    b = (folder/(k+".zlib")).read_bytes()
    raw += len(zlib.decompress(b))
    packed += len(b)
    summaries += len(dump(index["nodes"][k]).encode())
out = ["# 第四阶段 · 30 天记忆回放","",
"同一批 30 轮模拟对话，每天先读再提交当天变更。沿用第三阶段的写入、纠正、BGE 向量命中和主题展开，重新请求 DeepSeek 生成 120 次回复，温度 0。每个条件每题一次。统计 API 返回的整次输入，含系统提示和用户消息。未重跑写入，未计写入成本。","",
"1. 原网络使用第三阶段完整候选。",
"2. 仅窗口保留过去 7 天完整事件，8～14 天仅保留事件摘要，更早的事件退出普通候选。相关状态和澄清单独保留，归纳也可能转述旧事。",
"3. 窗口＋唤醒按原余弦相似度 ≥ 0.50 或命中归纳的证据回查完整事件，另允许沿命中事件当日有效归纳反查最多两条。只在当轮恢复，不刷新事件日期。",
"4. 原话唤醒是看过前三组后追加的探索组。归纳仅作索引，优先取其来源，再补直接命中与反查，最多恢复三条用户原话。反查要求当轮至少一个种子达阈值。没有时间、人物或情绪权重。","",
"## 实测结果","","|组别|输入 Token|相比原网络节省|输出 Token|末十天输入|调档轮次|调档条次|其中超过14天|","|---|---:|---:|---:|---:|---:|---:|---:|"]
for j,g in enumerate(groups):
    rows = data[j::4]
    total = sum(r["tokens"] for r in rows)
    if not j: base = total
    out.append(f'|{g}|{total}|{1-total/base:.1%}|{sum(r["output"] for r in rows)}|{sum(r["tokens"] for r in rows[-10:])}|{sum(bool(r["routes"]) for r in rows)}|{sum(len(r["routes"]) for r in rows)}|{sum(int(r["day"][1:])-int(k[1:])>14 for r in rows for k in r["routes"])}|')
out.extend(["",f"月底 30 条事件中，7 条保留全文，7 条普通检索可见摘要，16 条沉睡。23 条旧事件全文原为 {raw} 字节，逐条 zlib 压缩后 {packed} 字节，另存摘要 {summaries} 字节。合计 {packed+summaries} 字节。只比较事件载荷，未计索引、文件系统开销和向量。原实验日志未删除。","",
"## 对照观察","",
"- D14 和 D26 四组都能按顺序说出相机故障和小林换班。仅窗口仍能借助后续归纳回答。",
"- D28 仅窗口转去问超市买的红薯。其他三组都联系到旧车站和留城决定。",
"- D29 四组都没有编造外套颜色。仅窗口和完整唤醒照搬了 R21 的晴天下午，与 D01 的雨天冲突。原话唤醒未复述错误，但没有修复库中的 R21。",
"- D30 两个唤醒组通过 D27 → R27 → D07 找到交稿前的求助。原网络回复把 D27 说成今天。",
"- D24 原话唤醒将超市买红薯也带回留城话题，存在过度联想。D23 仍缺少主动求助的反例。不能据此推断整体准确率。",
"- 回放检查覆盖逐日输入、窗口边界、归档往返、澄清随事件返回、失效归纳过滤。只验证读取层，未测试大规模检索速度。","",
"## 每天的同题回复",""])
for i in range(0,120,4):
    row = data[i]
    out.extend([f'### {row["day"]}　用户', "", row["user"],""])
    for r in data[i:i+4]:
        paths = [" → ".join([v,k]) if v!=k else k for k,via in r["routes"].items() for v in via]
        out.extend([f'**{r["group"]}**　输入 {r["tokens"]} Token　调档 {"、".join(paths) or "无"}',"",r["reply"],""])
(root/"stage4-report.md").write_text("\n".join(out),encoding="utf8")
print("\n".join(out[11:19]))
