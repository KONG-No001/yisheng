"""Temporary loopback adapter for the five benchmark clients."""

import json
import os
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / "local" / "p13"
LOCAL.mkdir(parents=True, exist_ok=True)
MODEL = "deepseek-v4-flash"


def run(client, model):
    import torch
    from sentence_transformers import SentenceTransformer

    torch.set_num_threads(3)
    encoder = SentenceTransformer(
        str(
            Path(
                os.getenv("YISHENG_BGE", ROOT.parent / "memory-demo" / ".bge-small-zh")
            )
        ),
        device="cpu",
    )
    encoder.encode(["预热"])
    lock = threading.Lock()
    token = secrets.token_urlsafe(24)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, obj, code=200):
            data = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            if self.headers.get("authorization") != "Bearer " + token:
                return self.send({}, 403)
            tag = self.path.split("/")[1]
            if tag == "stop":
                self.send({})
                threading.Thread(target=self.server.shutdown).start()
                return
            t = time.perf_counter()
            payload = json.loads(self.rfile.read(int(self.headers["content-length"])))
            try:
                if "embeddings" in self.path:
                    v = payload["input"]
                    if isinstance(v, str):
                        v = [v]
                    if v and not isinstance(v[0], str):
                        import tiktoken

                        enc = tiktoken.get_encoding("cl100k_base")
                        v = [enc.decode(a) for a in v]
                    with lock:
                        arr = encoder.encode(v, normalize_embeddings=True).tolist()
                    result = {
                        "object": "list",
                        "model": "bge-small-zh",
                        "data": [
                            {"object": "embedding", "index": i, "embedding": a}
                            for i, a in enumerate(arr)
                        ],
                        "usage": {"prompt_tokens": 0, "total_tokens": 0},
                    }
                    kind = "embed"
                else:
                    messages = payload["messages"]
                    fmt = payload.get("response_format") or {}
                    extra = {}
                    if fmt.get("type") in ("json_object", "json_schema"):
                        extra["response_format"] = {"type": "json_object"}
                        if fmt["type"] == "json_schema":
                            messages.append(
                                {
                                    "role": "user",
                                    "content": "Return JSON matching this schema exactly: "
                                    + json.dumps(
                                        fmt["json_schema"]["schema"], ensure_ascii=False
                                    ),
                                }
                            )
                    if payload.get("tools"):
                        extra["tools"] = payload["tools"]
                    r = client.chat.completions.create(
                        model=model,
                        temperature=0,
                        extra_body={"thinking": {"type": "disabled"}},
                        messages=messages,
                        max_tokens=4096,
                        **extra,
                    )
                    result = r.model_dump(exclude_none=True)
                    kind = "chat"
                with lock, (LOCAL / "usage.jsonl").open("a", encoding="utf8") as f:
                    print(
                        json.dumps(
                            [
                                tag,
                                kind,
                                result["usage"]["prompt_tokens"],
                                result["usage"].get("completion_tokens", 0),
                                round(time.perf_counter() - t, 3),
                                time.time(),
                            ]
                        ),
                        file=f,
                    )
                self.send(result)
            except Exception as e:  # noqa: BLE001 - never expose upstream credentials
                print(tag, type(e).__name__, getattr(e, "status_code", ""), flush=True)
                self.send({"error": {"message": type(e).__name__}}, 500)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        (LOCAL / "gateway").write_text(json.dumps([server.server_port, token]))
        print("ready", flush=True)
        server.serve_forever()
        (LOCAL / "gateway").unlink()


if __name__ == "__main__":
    from experiments.settings import make_client

    with make_client() as client:
        run(client, MODEL)
