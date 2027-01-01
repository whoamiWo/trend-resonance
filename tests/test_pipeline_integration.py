"""离线集成测试：验证「社区反哺候选集 → 真实增速 → 跨源共振」核心修复。"""

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from radar.pipeline import run_pipeline


def _week_ts(weeks_ago: int = 0) -> int:
    today = datetime.now(UTC).date() - timedelta(weeks=weeks_ago)
    sunday = today - timedelta(days=(today.weekday() + 1) % 7)
    return int(datetime(sunday.year, sunday.month, sunday.day, tzinfo=UTC).timestamp())


@pytest.mark.asyncio
async def test_community_discovered_repo_enters_resonance(tmp_path):
    def handler(req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if "search/repositories" in url:
            return httpx.Response(200, json={"items": [
                {"full_name": "other/repo", "html_url": "https://github.com/other/repo",
                 "stargazers_count": 500, "forks_count": 20, "created_at": "2025-01-01T00:00:00Z",
                 "description": "search candidate"}
            ]})
        if "hn.algolia.com" in url:
            return httpx.Response(200, json={"hits": [
                {"objectID": "42", "title": "uv is fast", "url": "https://github.com/astral-sh/uv",
                 "points": 120, "num_comments": 30, "created_at": "2027-01-01T00:00:00Z"}
            ]})
        if "global.v2ex.co" in url:
            xml = """<?xml version="1.0" encoding="utf-8"?>
            <feed xmlns="http://www.w3.org/2005/Atom"><entry>
              <title>推荐 https://github.com/astral-sh/uv 这个开源项目</title>
              <link href="https://www.v2ex.com/t/99" /><id>tag:v2ex,2027:/t/99</id>
              <published>2027-01-01T00:00:00Z</published></entry></feed>"""
            return httpx.Response(200, text=xml)
        if "api.juejin.cn" in url:
            return httpx.Response(200, json={"data": []})
        if "/stargazers/history" in url:
            return httpx.Response(200, json=[{"week": _week_ts(), "total": 300, "days": [40, 50, 60, 50, 50, 25, 25]}])
        if url.endswith(("/repos/astral-sh/uv", "/repos/other/repo")):
            repo = url.rsplit("/repos/", 1)[1]
            return httpx.Response(200, json={
                "full_name": repo, "html_url": f"https://github.com/{repo}",
                "stargazers_count": 1000, "forks_count": 50,
                "created_at": "2025-01-01T00:00:00Z", "description": "meta",
            })
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        md, js, health = await run_pipeline(days=30, top_n=5, out_dir=tmp_path, client=client)

    assert all(h.ok for h in health), [h.error for h in health]
    payload = json.loads(js.read_text(encoding="utf-8"))
    titles = [r["repo"] for r in payload["resonance"]]
    assert "astral-sh/uv" in titles
    uv = next(r for r in payload["resonance"] if r["repo"] == "astral-sh/uv")
    assert uv["multi_source"] == 3  # github 增速 + hn + v2ex
    assert set(uv["sources"]) == {"github", "hackernews", "v2ex"}
    assert uv["delta_30d"] > 0
    assert "https://github.com/astral-sh/uv" in md.read_text(encoding="utf-8")
