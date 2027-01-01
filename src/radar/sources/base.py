"""HTTP 传输层：超时、403/429 退避与单源失败隔离。"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from typing import TypeVar

import httpx
from pydantic import BaseModel

from radar.core.models import SourceHealth, SourceName

T = TypeVar("T")
HEADERS = {
    "User-Agent": "trend-resonance-radar/0.1 (+https://github.com/; research probe)",
    "Accept": "application/json, application/xml, text/xml, */*",
}


class SourceConfig(BaseModel):
    timeout: float = 12.0
    max_retries: int = 2
    token: str = ""


class QuotaExhausted(RuntimeError):
    """主配额已耗尽：应立即短路整批请求，避免逐仓重试造成长时间空转。"""


async def request(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    cfg: SourceConfig,
    headers: dict[str, str] | None = None,
    json_body: dict | None = None,
    params: dict | None = None,
) -> httpx.Response:
    merged = {**HEADERS, **(headers or {})}
    if cfg.token and "api.github.com" in url:
        merged["Authorization"] = f"Bearer {cfg.token}"
    last_exc: Exception | None = None
    for attempt in range(cfg.max_retries + 1):
        try:
            resp = await client.request(
                method, url, headers=merged, params=params, json=json_body, timeout=cfg.timeout
            )
            if resp.status_code in (403, 429):
                reset = resp.headers.get("x-ratelimit-reset")
                remaining = resp.headers.get("x-ratelimit-remaining")
                if remaining == "0" and reset and reset.isdigit():
                    wait = max(int(float(reset) - time.time()), 0)
                    raise QuotaExhausted(
                        f"主配额耗尽，约 {wait}s 后恢复（reset={reset}）；"
                        "请配置 GITHUB_TOKEN 或降低 candidate_repos"
                    )
                if attempt < cfg.max_retries:
                    retry_after = resp.headers.get("retry-after")
                    delay = min(2.0 ** (attempt + 1), 6.0)
                    if retry_after and retry_after.isdigit():
                        delay = min(float(retry_after), 6.0)
                    await asyncio.sleep(delay)
                    continue
            resp.raise_for_status()
            return resp
        except (httpx.HTTPError, OSError) as exc:
            last_exc = exc
            if attempt >= cfg.max_retries:
                raise
            await asyncio.sleep(0.5 * (2**attempt))
    raise RuntimeError(f"request failed: {last_exc}")


async def guard(
    source: SourceName,
    endpoint: str,
    fn: Callable[[], T],
) -> tuple[T, SourceHealth]:
    started = time.monotonic()
    try:
        result = await fn()
        return result, SourceHealth(
            source=source,
            ok=True,
            items=len(result) if hasattr(result, "__len__") else 1,
            endpoint=endpoint,
            elapsed_s=round(time.monotonic() - started, 2),
        )
    except Exception as exc:  # noqa: BLE001 - 单源失败必须隔离
        return [], SourceHealth(
            source=source,
            ok=False,
            endpoint=endpoint,
            error=f"{type(exc).__name__}: {str(exc)[:180]}",
            elapsed_s=round(time.monotonic() - started, 2),
        )
