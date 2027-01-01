"""GitHub Search 发现、仓库元数据校验与 stargazers/history 真实 30 天日增星回溯。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx

from radar.core.models import Item, RepoGrowth
from radar.core.normalizer import parse_iso
from radar.sources.base import SourceConfig, request

API_VERSION = {"X-GitHub-Api-Version": "2026-03-10"}


async def search_repos(
    client: httpx.AsyncClient, cfg: SourceConfig, queries: list[str], per_query: int
) -> list[Item]:
    items: list[Item] = []
    seen: set[str] = set()
    for q in queries:
        resp = await request(
            client,
            "GET",
            "https://api.github.com/search/repositories",
            cfg=cfg,
            params={"q": q, "per_page": per_query, "sort": "stars", "order": "desc"},
            headers=API_VERSION,
        )
        for raw in resp.json().get("items", []):
            full = raw.get("full_name", "")
            if not full or full.lower() in seen:
                continue
            seen.add(full.lower())
            items.append(
                Item(
                    source="github",
                    external_id=full,
                    title=full,
                    url=raw.get("html_url", f"https://github.com/{full}"),
                    published_at=parse_iso(raw.get("created_at")),
                    interaction=int(raw.get("stargazers_count") or 0),
                    metrics={
                        "stars": int(raw.get("stargazers_count") or 0),
                        "forks": int(raw.get("forks_count") or 0),
                    },
                    repo=full.lower(),
                    snippet=(raw.get("description") or "")[:300],
                )
            )
    return items


async def fetch_repo_meta(
    client: httpx.AsyncClient, cfg: SourceConfig, repos: list[str]
) -> dict[str, Item]:
    """校验社区抽出的 owner/repo 是否真实存在，并补齐 stars/forks/创建时间。"""
    meta: dict[str, Item] = {}
    for repo in repos:
        try:
            resp = await request(
                client, "GET", f"https://api.github.com/repos/{repo}", cfg=cfg, headers=API_VERSION
            )
        except httpx.HTTPError:
            continue  # 404/403 视为无效候选，避免误抽路径进入共振
        raw = resp.json()
        full = (raw.get("full_name") or repo).lower()
        meta[repo.lower()] = Item(
            source="github",
            external_id=full,
            title=full,
            url=raw.get("html_url", f"https://github.com/{full}"),
            published_at=parse_iso(raw.get("created_at")),
            interaction=int(raw.get("stargazers_count") or 0),
            metrics={
                "stars": int(raw.get("stargazers_count") or 0),
                "forks": int(raw.get("forks_count") or 0),
            },
            repo=full,
            snippet=(raw.get("description") or "")[:300],
        )
    return meta


def _daily_from_history(weeks: list[dict], window_days: int, now: datetime) -> list[tuple[str, int]]:
    """weeks: 最近周在前；days 从周日开始。返回最近 window_days 天的 (YYYY-MM-DD, 增星)。"""
    out: list[tuple[str, int]] = []
    for week in weeks[:6]:
        sunday = datetime.fromtimestamp(int(week["week"]), tz=UTC).date()
        for idx, val in enumerate(week.get("days", [])):
            day = sunday + timedelta(days=idx)
            if day <= now.date():
                out.append((day.isoformat(), int(val)))
    out.sort(key=lambda x: x[0])
    return out[-window_days:]


async def fetch_growth(
    client: httpx.AsyncClient,
    cfg: SourceConfig,
    repos: list[str],
    *,
    window_days: int = 30,
    limit: int = 40,
    meta: dict[str, Item] | None = None,
    anomaly_daily_share: float = 0.6,
    anomaly_min_age_days: int = 14,
    low_fork_star_ratio: float = 0.01,
) -> list[RepoGrowth]:
    results: list[RepoGrowth] = []
    now = datetime.now(UTC)
    meta = meta or {}
    for repo in repos[:limit]:
        key = repo.lower()
        item = meta.get(key)
        try:
            resp = await request(
                client,
                "GET",
                f"https://api.github.com/repos/{key}/stargazers/history",
                cfg=cfg,
                params={"per_page": 6, "page": 1},
                headers=API_VERSION,
            )
        except httpx.HTTPError:
            continue
        weeks = resp.json()
        if not isinstance(weeks, list):
            continue
        daily = _daily_from_history(weeks, window_days, now)
        delta = sum(v for _, v in daily)
        stars = item.metrics.get("stars", 0) if item else 0
        forks = item.metrics.get("forks", 0) if item else 0
        published_at = item.published_at if item else None
        flags: list[str] = []
        age_days = (now - published_at).days if published_at else 999
        peak = max((v for _, v in daily), default=0)
        if peak > 0 and peak / max(delta, 1) > anomaly_daily_share and age_days > anomaly_min_age_days:
            flags.append(f"单日增星占比>{int(anomaly_daily_share * 100)}%（峰值 {peak}/{delta}）")
        if stars > 0 and forks / stars < low_fork_star_ratio and delta >= 100:
            flags.append(f"低 fork 比（{forks}/{stars} = {forks / stars:.2%}）")
        if key.startswith("awesome-") or "awesome" in key:
            flags.append("合集类仓库")
        results.append(
            RepoGrowth(
                repo=key,
                stars_total=stars,
                delta_30d=delta,
                daily=daily,
                description=item.snippet if item else "",
                created_at=published_at.date().isoformat() if published_at else "",
                forks=forks,
                anomaly_flags=flags,
            )
        )
    return sorted(results, key=lambda r: r.delta_30d, reverse=True)
