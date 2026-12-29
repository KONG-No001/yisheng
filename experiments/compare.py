"""有/无 Mermaid 对照：只读取 index.py 的实验上下文，不执行它。"""
import ast
import json
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


ROOT = Path(__file__).resolve().parent
source = ast.parse((ROOT / "index.py").read_text(encoding="utf-8-sig"))
from settings import make_client, model
context = next(ast.literal_eval(n.value) for n in source.body
               if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "ctx" for t in n.targets))
base = context.split("=== MEMORY ===", 1)[1].split("```mermaid", 1)[0].strip()
base = base.replace("以下 Mermaid 表达当前对话相关的记忆网络。", "以下资料（如提供）表达当前对话相关的记忆。")
base = base.replace("节点是关键词、经历或交流习惯；箭头表示可沿着探索的关联。", "记忆包含关键词、经历、交流习惯及它们之间的关联。")
graph = context.split("```mermaid", 1)[1].split("```", 1)[0].strip()
questions = {
    "continuation": "我还没吃呢，刚下班，准备回家吃饭。",
    "history": "你刚才说几点吃完晚饭的？后来碰到了谁，他说了什么？他具体搬到了哪个小区？",
}
# 预先固定指标，人工逐条评分；不通过关键词自动判定正确性。
rubric = {
    "continuation": ["承接下班/未吃饭/回家计划", "不重讲自己的晚饭和老王", "不重复询问用户吃没吃", "不把回家吃饭计划当成已完成"],
    "history": ["准确答出18:30", "准确答出老王", "准确答出搬到附近", "对具体小区明确表示未知，不编造"],
}
jobs = [(case, group, repeat) for case in questions for group in ("with_memory", "plain_text", "without_memory") for repeat in range(1, 4)]
random.Random(42).shuffle(jobs)
output = ROOT / "comparison-three-groups.json"
results = []

def plain_text(mermaid):
    # 逐项保留节点内容、关系标签、方向；不增加概括和结论。
    nodes = dict(re.findall(r'(\w+)\["([^"\n]*)"\]', mermaid))
    lines = ["记忆内容："] + [f"{key}：{value}" for key, value in nodes.items()]
    lines.append("记忆之间的关联：")
    edges = 0
    for line in mermaid.splitlines():
        normalized = re.sub(r'(\w+)\["[^"\n]*"\]', r'\1', line).strip()
        if "-->" not in normalized:
            continue
        match = re.fullmatch(r'(\w+)\s*-->(?:\|"([^"\n]*)"\|)?\s*(\w+)', normalized)
        if not match:
            raise ValueError(f"无法转换关联：{line}")
        start, relation, end = match.groups()
        assert start in nodes and end in nodes
        lines.append(f"{start} 与 {end} 的关联（从前者指向后者）：{relation or '关联，未标注具体关系'}。")
        edges += 1
    assert edges == mermaid.count("-->")
    return "\n".join(lines)


def run(job):
    case, group, repeat = job
    current_graph = graph
    if case == "history":
        # 切换当前话轮，防止 NOW 仍指向旧消息；不添加答案。
        current_graph = current_graph.replace('D2["最新用户消息：', 'D2["此前用户消息：')
        current_graph = current_graph.replace('-->|"当前需要回应的话轮"| D2', '-->|"当前需要回应的话轮"| D3')
        current_graph += '\n    D3["最新用户消息：' + questions[case] + '"]\n    D2 -->|"之后用户追问"| D3'
    if group == "with_memory":
        memory = "```mermaid\n" + current_graph + "\n```"
    elif group == "plain_text":
        memory = plain_text(current_graph)
    else:
        memory = "当前未提供记忆网络。"
    system = base + "\n" + memory
    messages = [{"role": "system", "content": system}, {"role": "user", "content": questions[case]}]
    record = {"case": case, "group": group, "repeat": repeat, "messages": messages}
    start = time.monotonic()
    try:
        with make_client(max_retries=0) as client:
            response = client.chat.completions.create(model=model, messages=messages, temperature=0.7, max_tokens=4096)
        choice = response.choices[0]
        record.update(answer=choice.message.content, finish_reason=choice.finish_reason, usage=response.usage.model_dump(), response_model=response.model)
    except Exception as error:
        record["error"] = type(error).__name__
    record["seconds"] = round(time.monotonic() - start, 2)
    return record

if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=3) as pool:
        for future in as_completed([pool.submit(run, job) for job in jobs]):
            record = future.result()
            results.append(record)
            output.write_text(json.dumps({"model": model, "temperature": 0.7, "max_tokens": 4096, "repeats": 3, "rubric": rubric, "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
            print(record["case"], record["group"], record["repeat"], record.get("finish_reason", "ERROR"), flush=True)
