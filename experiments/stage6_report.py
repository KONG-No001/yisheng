"""Offline verification, no API calls."""
import json
from stage6 import CASES, OUT, Q, load

def report():
    labels={"blank":"无记忆","work-only":"仅工作记忆","live":"仅重查当前库","archive-only":"仅查询档案",
            "both":"工作记忆＋查询档案","missing":"屏蔽原文快照","resume-blank":"恢复任务｜仅档案",
            "resume-work":"恢复任务｜含工作记忆","meaning":"当时的理解","reply":"当时的回复"}
    traces={k:load(k) for k in labels}
    orig=load("lookup-O01")
    old=json.loads(orig["calls"][0]["results"][0]["content"])
    new=load("library")[0]
    assert old==load("snapshot-O01") and old["quote"]!=new["quote"]
    assert (OUT/new["source"]["path"]).read_text(encoding="utf8").split("\n\n")[6]==new["quote"]
    for key,t in traces.items():
        assert t["pid"]!=orig["pid"]
        assert [m["role"] for m in t["start"]] in (["system","user"],["system","system","user"])
        initial=json.dumps([t["start"],t["tools"]],ensure_ascii=False)
        assert old["quote"] not in initial and old["source"]["path"] not in initial
        if key in list(labels)[:6]:assert t["start"][-1]["content"]==Q
    def exact(k,field):
        return traces[k]["final"].get(field)==old[field]
    work=load("working")[0]
    lines=["# 第六阶段 · 清空会话后回忆工具查询","",
        "文章为本地自写测试材料。首次查询和回忆由不同 Python 进程运行，每个问题另起 messages。DeepSeek 自主选工具，BGE 只检索任务目标与概括，原文按编号读取。工作区由脚本记录，不含段落、出处或文章标题。模拟 5 月 1 日查询，插入三次相似查询后覆盖资料库，到 6 月 1 日回忆。这里单独测试持久化工作区与归档，没有重跑全年窗口。","",
        "## 版本对照","","> "+old["quote"],"","[当时的 v1 快照](snapshot-O01.json)","","> "+new["quote"],"","[当前 v2 文件](library/ferry.md)","",
        "## 同题对照","",Q,"","|可用信息|原文逐字一致|出处四字段一致|","|---|---|---|"]
    for k in list(labels)[:6]:
        lines.append("|"+labels[k]+"|"+"|".join("是" if exact(k,f) else "否" for f in ["quote","source"])+"|")
    lines+=["","原文直接比较字符串，保留标点。出处比较标题、路径、段落和版本。仅重查返回的版本请对照下方原始回答。","",
            "## 任务和记录分离","","|检查项|完全一致|","|---|---|"]
    for k in ["resume-blank","resume-work"]:
        match=all(traces[k]["final"].get(f)==work[f] for f in ("task","completed","pending"))
        lines.append(f'|{labels[k]}|{match}|')
    for k,f in [("meaning","meaning"),("reply","answer")]:
        lines.append(f'|{labels[k]}|{traces[k]["final"].get(k)==orig["final"][f]}|')
    lines+=["","各条件各跑一次。档案能找到原文不代表模型能独立背出原文。屏蔽快照时仍可查看旧概述和旧回复。测试只检查恢复待办，没有执行制卡。","",
            "## 原始输入与工具链","","点击每项链接可查看初始上下文、工具定义、模型每轮调用、结果和 Token 用量。"]
    for k,t in [("lookup-O01",orig),*traces.items()]:
        lines+=["",f'### [{labels.get(k,"第一次查询")}]({k}.json)',"",t["start"][-1]["content"],""]
        for c in t["calls"]:
            for tool in c["message"].get("tool_calls",[]):
                fn=tool["function"]
                lines.append("- "+fn["name"]+" "+fn["arguments"])
        lines+=["",t["final"]["answer"],""]
    (OUT/"report.md").write_text("\n".join(lines),encoding="utf8")
    print("\n".join(lines[15:34]))

if __name__=="__main__":report()
