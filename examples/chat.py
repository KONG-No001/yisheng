"""可选在线示例。仅在显式运行时下载编码模型及请求付费 API。"""

import argparse
import json
import os
from datetime import date
from pathlib import Path

from yisheng import Engine, MemoryEngine


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--integrated", action="store_true", help="使用独立的 local/memory.db"
    )
    args = parser.parse_args()
    key = os.getenv("DEEPSEEK_API_KEY")
    if not key:
        raise SystemExit(
            "在线模式需要 DEEPSEEK_API_KEY。离线请运行 python examples/hello_world.py"
        )
    from openai import OpenAI
    from sentence_transformers import SentenceTransformer

    model = os.environ.get("YISHENG_MODEL", "deepseek-v4-flash")
    encoder = SentenceTransformer("BAAI/bge-small-zh-v1.5", device="cpu")
    client = OpenAI(api_key=key, base_url="https://api.deepseek.com", timeout=60)

    def encode(texts):
        return encoder.encode(texts, normalize_embeddings=True, show_progress_bar=False)

    def generate(policy, context):
        result = client.chat.completions.create(
            model=model,
            temperature=0,
            response_format={"type": "json_object"},
            extra_body={"thinking": {"type": "disabled"}},
            messages=[
                {"role": "system", "content": policy},
                {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
            ],
        )
        return json.loads(result.choices[0].message.content), [
            result.usage.prompt_tokens,
            result.usage.completion_tokens,
        ]

    def library(day):
        return [
            {
                "subject": "气味和记忆",
                "quote": "冬天闻到糖炒栗子的香气，我就想起那把旧竹椅。",
                "source": {"title": "示例手记", "paragraph": 1, "version": "v1"},
            }
        ]

    path = Path("local/memory.db" if args.integrated else "local/chat.db")
    engine = MemoryEngine if args.integrated else Engine
    path.parent.mkdir(exist_ok=True)
    print("使用 DeepSeek 在线模型并保留本地记录。输入 /quit 退出。")
    with client, engine(path, encode, generate, library) as agent:
        while True:
            try:
                q = input("你 > ").strip()
            except EOFError:
                break
            if q == "/quit":
                break
            if q:
                print("忆生 >", agent.observe(date.today().isoformat(), q))


if __name__ == "__main__":
    main()
