"""A small offline example using the integrated engine."""

from pathlib import Path
from tempfile import TemporaryDirectory

from hello_world import encode

from yisheng import MemoryEngine


def generate(_prompt, ctx):
    if "quotes" in ctx and "user" not in ctx:
        return {"idea": [["拍鸟前会检查相机", 1, 2]]}, [0, 0]
    text = ctx["user"]
    return {"a": "记下了。", "m": [[text, text]]}, [0, 0]


def main():
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "memory.db"
        with MemoryEngine(path, encode, generate) as agent:
            agent.observe("2025-01-01", "去北湖拍鸟前给相机充了电。")
            agent.observe("2025-01-02", "今天拍鸟前插卡试拍了一张。")
            print("睡眠候选", agent.sleep(), agent.claims())
        with MemoryEngine(path, encode, generate) as agent:
            agent.observe("2025-02-01", "今天出门拍鸟前又检查了相机。")
            print("核验", agent.review("S1", 3, "拍鸟前又检查了相机", "支持")["result"])
            ctx = agent.context("2025-02-02", "去拍鸟前我做过什么？")
            print("原话", ctx["quotes"])
            print("线索", ctx["hints"])


if __name__ == "__main__":
    main()
