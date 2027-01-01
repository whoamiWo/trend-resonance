import httpx
import pytest

from radar.core.models import Item, RepoGrowth
from radar.core.ranker import rank
from radar.core.resonance import build_clusters
from radar.core.summary import LLMConfig, SummaryCache, cluster_key, generate_leads, template_lead


def _ranked():
    items = [
        Item(source="github", external_id="a/b", title="a/b", url="https://github.com/a/b",
             metrics={"stars": 100, "forks": 5}, repo="a/b"),
        Item(source="v2ex", external_id="1", title="推荐 a/b", url="https://www.v2ex.com/t/1",
             interaction=12, repo="a/b"),
    ]
    growth = [RepoGrowth(repo="a/b", stars_total=100, delta_30d=500,
                         daily=[("2026-12-31", 500)], forks=5)]
    clusters, _ = build_clusters(items, growth)
    return rank(clusters, [], top_n=5)


@pytest.mark.asyncio
async def test_llm_generates_once_then_hits_cache(tmp_path):
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req.url.path)
        return httpx.Response(200, json={"choices": [{"message": {"content": "一句话导读"}}]})

    cfg = LLMConfig(api_key="test", cache_path=tmp_path / "cache.jsonl", top_n=10)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        first = await generate_leads(_ranked(), cfg, client=client)
        second = await generate_leads(_ranked(), cfg, client=client)
    assert first["a/b"] == "一句话导读"
    assert second["a/b"] == "一句话导读"
    assert len(calls) == 1  # 缓存命中不重复调用
    assert SummaryCache(cfg.cache_path).get(cluster_key(_ranked().resonance[0])) == "一句话导读"


@pytest.mark.asyncio
async def test_llm_failure_falls_back_to_template(tmp_path):
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    cfg = LLMConfig(api_key="test", cache_path=tmp_path / "cache.jsonl", top_n=10)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        leads = await generate_leads(_ranked(), cfg, client=client)
    assert leads["a/b"] == template_lead(_ranked().resonance[0])
    assert "+500" in leads["a/b"]


@pytest.mark.asyncio
async def test_no_key_returns_template_leads(tmp_path):
    cfg = LLMConfig(api_key="", cache_path=tmp_path / "cache.jsonl")
    leads = await generate_leads(_ranked(), cfg)
    assert "+500" in leads["a/b"]
