import httpx
import pytest

from radar.sources.base import QuotaExhausted, SourceConfig, guard, request


@pytest.mark.asyncio
async def test_quota_exhausted_short_circuits_without_retries():
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req.url)
        return httpx.Response(
            403,
            headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "9999999999"},
            json={"message": "API rate limit exceeded"},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(QuotaExhausted):
            await request(client, "GET", "https://api.github.com/repos/a/b", cfg=SourceConfig())
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_guard_isolates_quota_failure():
    async def failing():
        raise QuotaExhausted("主配额耗尽，约 100s 后恢复")

    _, health = await guard("github", "repos/{owner}/{repo}", failing)
    assert not health.ok
    assert "QuotaExhausted" in health.error
