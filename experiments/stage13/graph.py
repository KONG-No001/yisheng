import asyncio
import os
from datetime import datetime, timezone

from bench import MODEL, WORK, Q, access, days, new, recall, time, write

url, key = access("graphiti")
os.environ.update(
    OPENAI_BASE_URL=url,
    OPENAI_API_KEY=key,
    GRAPHITI_TELEMETRY_ENABLED="false",
    EMBEDDING_DIM="512",
    HOME=str(WORK),
    USERPROFILE=str(WORK),
)
from graphiti_core import Graphiti
from graphiti_core.driver.kuzu_driver import KuzuDriver
from graphiti_core.embedder.openai import OpenAIEmbedder, OpenAIEmbedderConfig
from graphiti_core.llm_client.config import LLMConfig
from graphiti_core.llm_client.openai_generic_client import OpenAIGenericClient


async def main():
    config = LLMConfig(
        api_key=key, base_url=url, model=MODEL, small_model=MODEL, temperature=0
    )
    graph = Graphiti(
        graph_driver=KuzuDriver(),
        llm_client=OpenAIGenericClient(config=config),
        embedder=OpenAIEmbedder(
            OpenAIEmbedderConfig(
                api_key=key,
                base_url=url,
                embedding_model="bge-small-zh",
                embedding_dim=512,
            )
        ),
    )
    await graph.build_indices_and_constraints()
    import kuzu

    conn = kuzu.Connection(graph.driver.db)
    if not conn.execute("CALL SHOW_INDEXES() RETURN *").get_all():
        for table, index, cols in [
            ("Entity", "node_name_and_summary", ["name", "summary"]),
            (
                "Episodic",
                "episode_content",
                ["content", "source", "source_description"],
            ),
            ("Community", "community_name", ["name"]),
            ("RelatesToNode_", "edge_name_and_fact", ["name", "fact"]),
        ]:
            conn.execute(f"CALL CREATE_FTS_INDEX('{table}', '{index}', {cols})")
    conn.close()
    d = new("graphiti")
    for i, text in enumerate(days(), 1):
        t = time.perf_counter()
        result = await graph.add_episode(
            name=f"day{i}",
            episode_body="用户：" + text,
            source_description="用户的每日对话",
            reference_time=datetime(2025, 1, i, 12, tzinfo=timezone.utc),
        )
        write(d, i, [x.fact for x in result.edges], t)
    for q in Q:
        t = time.perf_counter()
        records = await graph.search(q, num_results=4)
        recall(d, q, [x.fact for x in records], t)
    await graph.close()


asyncio.run(main())
