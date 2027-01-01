"""掘金官方公开热榜接口：含 view/like/collect/comment，实测无需 RSSHub。"""

from __future__ import annotations

import httpx

from radar.core.models import Item
from radar.core.normalizer import extract_repo
from radar.sources.base import SourceConfig, request

ARTICLE_URL = "https://juejin.cn/post/{content_id}"


async def fetch_items(
    client: httpx.AsyncClient, cfg: SourceConfig, api: str, categories: list[int], kind: str = "hot"
) -> list[Item]:
    out: list[Item] = []
    seen: set[str] = set()
    for category in categories:
        resp = await request(
            client,
            "GET",
            api,
            cfg=cfg,
            params={"category_id": category, "type": kind},
        )
        payload = resp.json()
        for row in payload.get("data") or []:
            content = row.get("content") or {}
            cid = str(content.get("content_id") or "")
            title = (content.get("title") or "").strip()
            if not cid or not title or cid in seen:
                continue
            seen.add(cid)
            counter = row.get("content_counter") or {}
            likes = int(counter.get("like") or 0)
            collects = int(counter.get("collect") or 0)
            comments = int(counter.get("comment_count") or 0)
            views = int(counter.get("view") or 0)
            url = ARTICLE_URL.format(content_id=cid)
            repo, _ = extract_repo(f"{title} {content.get('brief') or ''}", url)
            out.append(
                Item(
                    source="juejin",
                    external_id=cid,
                    title=title,
                    url=url,
                    interaction=likes + collects + comments,
                    metrics={
                        "view": views,
                        "like": likes,
                        "collect": collects,
                        "comment": comments,
                        "hot_rank": int(counter.get("hot_rank") or 0),
                    },
                    repo=repo,
                    snippet=(content.get("brief") or "")[:300],
                )
            )
    return out
