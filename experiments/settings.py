"""Credentials are read only when a live request needs a client."""

import os
from functools import lru_cache

model = os.getenv("YISHENG_MODEL", "deepseek-v4-flash")


def make_client(max_retries=1):
    key = os.getenv("DEEPSEEK_API_KEY")
    if not key:
        raise RuntimeError(
            "在线实验需要 DEEPSEEK_API_KEY。离线示例见 examples/hello_world.py。"
        )
    from openai import OpenAI

    return OpenAI(
        api_key=key,
        base_url="https://api.deepseek.com",
        timeout=60,
        max_retries=max_retries,
    )


class LazyClient:
    def __getattr__(self, key):
        return getattr(_client(), key)


_client = lru_cache(maxsize=1)(make_client)
client = LazyClient()
