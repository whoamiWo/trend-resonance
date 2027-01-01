"""V2EX Atom RSS：使用 global.v2ex.co 镜像（实测 www.v2ex.com 在部分网络超时）。"""

from __future__ import annotations

import httpx
from defusedxml import ElementTree as ET

from radar.core.models import Item
from radar.core.normalizer import canonical_url, extract_repo, parse_iso, strip_html
from radar.sources.base import SourceConfig, request

ATOM = "{http://www.w3.org/2005/Atom}"


def parse_atom(xml_text: str) -> list[Item]:
    root = ET.fromstring(xml_text)
    out: list[Item] = []
    for entry in root.findall(f"{ATOM}entry"):
        title = (entry.findtext(f"{ATOM}title") or "").strip()
        link_el = entry.find(f"{ATOM}link")
        url = (link_el.attrib.get("href") if link_el is not None else "") or ""
        summary = strip_html(entry.findtext(f"{ATOM}content") or entry.findtext(f"{ATOM}summary") or "")[:300]
        published = parse_iso(entry.findtext(f"{ATOM}published") or entry.findtext(f"{ATOM}updated"))
        repo, _ = extract_repo(f"{title} {summary}", url)
        out.append(
            Item(
                source="v2ex",
                external_id=(entry.findtext(f"{ATOM}id") or canonical_url(url)),
                title=title,
                url=canonical_url(url),
                published_at=published,
                interaction=0,  # 官方 RSS 不提供回复数
                metrics={},
                repo=repo,
                snippet=summary,
            )
        )
    return out


async def fetch_items(client: httpx.AsyncClient, cfg: SourceConfig, feeds: list[str]) -> list[Item]:
    out: list[Item] = []
    seen: set[str] = set()
    for feed in feeds:
        resp = await request(client, "GET", feed, cfg=cfg)
        for item in parse_atom(resp.text):
            if item.external_id not in seen:
                seen.add(item.external_id)
                out.append(item)
    return out
