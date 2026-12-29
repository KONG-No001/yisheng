"""离线演示。规则只识别下方几句示例，SQLite 和召回均使用真实引擎。"""

from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from yisheng import Engine


def encode(texts):
    """用字频向量演示检索，无网络、无模型下载。"""
    vectors = np.zeros((len(texts), 2048), dtype=np.float32)
    for row, text in zip(vectors, texts):
        for char in text:
            if char.isalnum():
                row[ord(char) % len(row)] += 1
        row /= np.linalg.norm(row) or 1
    return vectors


def generate(_policy, context):
    """用可重复的操作展示模型适配器的返回格式。"""
    text = context["user"]
    if text.endswith("？"):
        hit = next(iter(context["history"].values()), None)
        return {"a": hit["text"] if hit else "没找到相关记录。"}, [0, 0]
    if "搬到" in text:
        old_id = next(k for k, v in context["history"].items() if "薄荷" in v["text"])
        return {"a": "位置已更新。", "replace": [[old_id, text, text]]}, [0, 0]
    return {"a": "记下了。", "m": [[text, text]]}, [0, 0]


def main():
    with TemporaryDirectory() as folder:
        path = Path(folder) / "hello.db"
        with Engine(path, encode, generate, lambda day: []) as agent:
            for day, text in [
                ("2025-01-01", "薄荷放在厨房窗台。"),
                ("2025-01-02", "周末要去北湖拍鸟。"),
                ("2025-01-03", "薄荷搬到南阳台了。"),
            ]:
                print("你", text)
                print("忆生", agent.observe(day, text))
        print("—— 关闭数据库，一个月后重新打开 ——")
        with Engine(path, encode, generate, lambda day: []) as agent:
            question = "薄荷现在放在哪儿？"
            print("你", question)
            print("忆生", agent.observe("2025-02-03", question))
            hit = agent.recall(question, limit=1)[0]
            print("记忆链", agent.nodes[hit]["prev"], "→", hit)


if __name__ == "__main__":
    main()
