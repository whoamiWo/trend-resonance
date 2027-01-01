"""HN Algolia：英文极客早期信号。"""

from __future__ import annotations

import time

import httpx

from radar.core.models import Item
from radar.core.normalizer import extract_repo, parse_iso
from radar.sources.base import SourceConfig, request


async def fetch_items(client: httpx.AsyncClient, cfg: SourceConfig, lookback_days: int, hits: int) -> list[Item]:
    since = int(time.time()) - lookback_days * 86400
    resp = await request(
        client,
        "GET",
        "https://hn.algolia.com/api/v1/search_by_date",
        cfg=cfg,
        params={
            "tags": "story",
            "numericFilters": f"created_at_i>{since},points>10",
            "hitsPerPage": hits,
        },
    )
    out: list[Item] = []
    for hit in resp.json().get("hits", []):
        title = hit.get("title") or ""
        url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}"
        points = int(hit.get("points") or 0)
        comments = int(hit.get("num_comments") or 0)
        repo, _ = extract_repo(title, url)
        out.append(
            Item(
                source="hackernews",
                external_id=str(hit.get("objectID") or ""),
                title=title,
                url=url,
                published_at=parse_iso(hit.get("created_at")),
                interaction=points + 2 * comments,
                metrics={"points": points, "comments": comments},
                repo=repo,
            )
        )
    return out
