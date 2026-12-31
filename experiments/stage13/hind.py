import asyncio
import os
from datetime import datetime, timezone

import pgserver
from bench import MODEL, WORK, Q, access, days, new, recall, time, write

url, key = access("hindsight")
os.environ.update(
    HOME=str(WORK), USERPROFILE=str(WORK), OPENAI_BASE_URL=url, OPENAI_API_KEY=key
)
for k, v in {
    "LLM_PROVIDER": "openai",
    "LLM_MODEL": MODEL,
    "LLM_BASE_URL": url,
    "LLM_API_KEY": key,
    "EMBEDDINGS_PROVIDER": "openai",
    "EMBEDDINGS_OPENAI_MODEL": "bge-small-zh",
    "EMBEDDINGS_OPENAI_BASE_URL": url,
    "EMBEDDINGS_OPENAI_API_KEY": key,
    "EMBEDDINGS_OPENAI_DIMENSIONS": "512",
    "RERANKER_PROVIDER": "rrf",
    "TELEMETRY_ENABLED": "false",
}.items():
    os.environ["HINDSIGHT_API_" + k] = v


async def main(pg):
    os.environ["HINDSIGHT_API_DATABASE_URL"] = pg.get_uri()
    from hindsight_api.engine.memory_engine import MemoryEngine
    from hindsight_api.models import RequestContext

    eng = MemoryEngine(db_url=pg.get_uri())
    rc = RequestContext()
    bank = "bench" + str(time.time_ns())
    try:
        await eng.initialize()
        d = new("hindsight")
        for i, text in enumerate(days(), 1):
            t = time.perf_counter()
            r = await eng.retain_async(
                bank,
                text,
                event_date=datetime(2025, 1, i, 12, tzinfo=timezone.utc),
                request_context=rc,
            )
            write(d, i, r, t)
        for q in Q:
            t = time.perf_counter()
            r = await eng.recall_async(bank, q, request_context=rc)
            recall(d, q, [x.text for x in r.results], t)
    finally:
        await eng.close()


if __name__ == "__main__":
    folder = WORK / "pgdata"
    folder.mkdir(exist_ok=True)
    pg = pgserver.get_server(folder)
    try:
        asyncio.run(main(pg))
    finally:
        pg.cleanup()
