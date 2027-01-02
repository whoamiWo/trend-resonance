"""运营商动态采集器：JSON / RSS / RDF / SSR / HTML 五类源，逐源失败隔离。

全部源仅取标题、原文链接、来源与日期（不转载正文）；单源失败降级为
ok=False 的健康度记录，不阻塞其他源与日报主流程。
"""

from __future__ import annotations

import re
import ssl
import time
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from typing import Literal
from urllib.parse import urljoin

import httpx
from defusedxml import ElementTree as ET
from pydantic import BaseModel

from radar.core.models import OperatorItem
from radar.core.normalizer import parse_iso
from radar.sources.base import SourceConfig, request

RAW_UNICODE_ESCAPE = re.compile(r"\\u([0-9a-fA-F]{4})")
CBN_DATE_RE = re.compile(r"/art/(\d{4})/(\d{1,2})/(\d{1,2})/")


class OperatorSource(BaseModel):
    id: str
    label: str
    region: Literal["cn", "global"] = "cn"
    type: Literal["json", "rss", "rdf", "ssr", "html"]
    url: str
    encoding: str = "utf-8"
    list_path: str = ""
    fields: dict[str, str] = {}
    link_pattern: str = ""
    article_url_template: str = ""
    limit: int = 15
    min_items: int = 3  # 采到条数低于该值（但未失败）时在日报健康度区标黄
    max_age_days: int = 90  # 超过该天数的旧闻不再展示；<=0 表示不过滤


LEGACY_SERVER_CONNECT_FLAG = getattr(ssl, "OP_LEGACY_SERVER_CONNECT", 0x00000004)


def ssl_context() -> ssl.SSLContext:
    """10086 等国内站点要求 legacy TLS 重协商，默认上下文会握手失败。

    Python 3.12/3.13 未暴露具名常量，回落 OpenSSL 原始位
    SSL_OP_LEGACY_SERVER_CONNECT=0x4；3.14+ 直接用具名常量。
    """
    ctx = ssl.create_default_context()
    ctx.options |= LEGACY_SERVER_CONNECT_FLAG
    return ctx


def make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(follow_redirects=True, verify=ssl_context())


def _unescape_ssr(text: str) -> str:
    """Nuxt SSR 数据中的 \\uXXXX 转义；中文为原始字符，逐个安全还原。"""
    return RAW_UNICODE_ESCAPE.sub(lambda m: chr(int(m.group(1), 16)), text)


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    value = value.strip()
    dt = parse_iso(value)
    if dt:
        return dt
    try:
        dt = parsedate_to_datetime(value)
        return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=UTC)
    except (TypeError, ValueError):
        return None


def _dig(data: dict, path: str):
    cur: object = data
    for key in path.split("."):
        if not isinstance(cur, dict) or key not in cur:
            return None
        cur = cur[key]
    return cur


def _parse_json(source: OperatorSource, payload: dict) -> list[OperatorItem]:
    rows = _dig(payload, source.list_path) or []
    fields = source.fields or {"title": "title", "url": "url", "date": ""}
    out: list[OperatorItem] = []
    for row in rows:
        title = str(row.get(fields.get("title", "") or "", "") or "").strip()
        href = str(row.get(fields.get("url", "") or "", "") or "").strip()
        if not title or not href:
            continue
        url = urljoin(source.url, href)
        date = _parse_date(str(row.get(fields.get("date", "") or "", "") or ""))
        out.append(
            OperatorItem(
                operator=source.label,
                region=source.region,
                source_name=source.id,
                title=title,
                url=url,
                published_at=date,
            )
        )
    return _latest(out, source.limit, source.max_age_days)


def _latest(items: list[OperatorItem], limit: int, max_age_days: int = 90) -> list[OperatorItem]:
    cutoff = datetime.now(UTC) - timedelta(days=max_age_days) if max_age_days > 0 else None
    if cutoff is not None:
        items = [it for it in items if it.published_at is None or it.published_at >= cutoff]
    items.sort(key=lambda it: it.published_at or datetime.min.replace(tzinfo=UTC), reverse=True)
    seen: set[str] = set()
    out: list[OperatorItem] = []
    for it in items:
        if it.url in seen:
            continue
        seen.add(it.url)
        out.append(it)
        if len(out) >= limit:
            break
    return out


def _parse_rss(source: OperatorSource, xml_text: str) -> list[OperatorItem]:
    root = ET.fromstring(xml_text)
    out: list[OperatorItem] = []
    for entry in root.findall(".//{*}item"):
        # 部分源（如中国电信香港）标题 CDATA 末尾带多余 ">"
        title = re.sub(r"[\s>]+$", "", (entry.findtext("{*}title") or "").strip())
        link = (entry.findtext("{*}link") or "").strip()
        if not title or not link:
            continue
        out.append(
            OperatorItem(
                operator=source.label,
                region=source.region,
                source_name=source.id,
                title=title,
                url=link,
                published_at=_parse_date(entry.findtext("{*}date") or entry.findtext("{*}pubDate")),
            )
        )
    return _latest(out, source.limit, source.max_age_days)


UNICOM_ENTRY_RE = re.compile(
    r'articleId:"([0-9a-fA-F-]{36})",title:"([^"]+)"'
)
ONLINE_TIME_RE = re.compile(r"onlineTime:(\d{12,14})")


def _parse_ssr(source: OperatorSource, text: str) -> list[OperatorItem]:
    out: list[OperatorItem] = []
    for match in UNICOM_ENTRY_RE.finditer(text):
        article_id, raw_title = match.group(1), _unescape_ssr(match.group(2))
        title = raw_title.strip()
        if not title:
            continue
        url = source.article_url_template.format(article_id=article_id)
        published = None
        time_match = ONLINE_TIME_RE.search(text, match.end(), match.end() + 600)
        if time_match:
            published = datetime.fromtimestamp(int(time_match.group(1)) / 1000, tz=UTC)
        out.append(
            OperatorItem(
                operator=source.label,
                region=source.region,
                source_name=source.id,
                title=title,
                url=url,
                published_at=published,
            )
        )
    return _latest(out, source.limit, source.max_age_days)


class _LinkCollector(HTMLParser):
    def __init__(self, pattern: re.Pattern[str] | None) -> None:
        super().__init__()
        self._pattern = pattern
        self._href = ""
        self._text: list[str] = []
        self._label = ""
        self.links: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_d = {k: (v or "").strip() for k, v in attrs}
        if tag == "a":
            href = attrs_d.get("href", "")
            if not href.startswith(("http", "/", "#")) or href in ("", "#"):
                return
            if self._pattern and not self._pattern.search(href):
                return
            self._href = href
            self._text = []
            # 图标卡片类链接没有可见文本，回退 aria-label / title；<img alt> 见下
            self._label = attrs_d.get("aria-label") or attrs_d.get("title") or ""
        elif tag == "img" and self._href and not self._label:
            self._label = attrs_d.get("alt", "")

    def handle_data(self, data: str) -> None:
        if self._href:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href:
            title = re.sub(r"\s+", " ", "".join(self._text)).strip() or self._label
            if title:
                self.links.append((self._href, title))
            self._href = ""
            self._text = []
            self._label = ""


def _parse_html(source: OperatorSource, text: str) -> list[OperatorItem]:
    pattern = re.compile(source.link_pattern) if source.link_pattern else None
    parser = _LinkCollector(pattern)
    parser.feed(text)
    out: list[OperatorItem] = []
    for href, title in parser.links:
        url = urljoin(source.url, href)
        published = None
        if date_match := CBN_DATE_RE.search(href):
            published = parse_iso(
                f"{date_match.group(1)}-{int(date_match.group(2)):02d}-{int(date_match.group(3)):02d}"
            )
        out.append(
            OperatorItem(
                operator=source.label,
                region=source.region,
                source_name=source.id,
                title=title[:120],
                url=url,
                published_at=published,
            )
        )
    return _latest(out, source.limit, source.max_age_days)


async def _fetch_source(
    client: httpx.AsyncClient,
    source: OperatorSource,
    http_cfg: SourceConfig,
) -> list[OperatorItem]:
    resp = await request(
        client, "GET", source.url, cfg=http_cfg,
        headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"},
    )
    if source.type == "json":
        return _parse_json(source, resp.json())
    body = resp.content.decode(source.encoding, errors="replace")
    if source.type in ("rss", "rdf"):
        return _parse_rss(source, body)
    if source.type == "ssr":
        return _parse_ssr(source, body)
    return _parse_html(source, body)


async def fetch_all(
    client: httpx.AsyncClient,
    sources: list[dict],
    http_cfg: SourceConfig,
) -> tuple[list[OperatorItem], list[dict]]:
    """逐源采集并隔离失败；健康度以 operator:<id> 标识。"""
    items: list[OperatorItem] = []
    health: list[dict] = []
    for raw in sources:
        src = OperatorSource.model_validate(raw)
        started = time.monotonic()
        try:
            fetched = await _fetch_source(client, src, http_cfg)
            items.extend(fetched)
            health.append(
                {
                    "source": f"operator:{src.id}",
                    "ok": True,
                    "items": len(fetched),
                    "endpoint": src.url,
                    "error": "",
                    "elapsed_s": round(time.monotonic() - started, 2),
                    "min_items": src.min_items,
                }
            )
        except Exception as exc:  # noqa: BLE001 - 单源失败必须隔离
            health.append(
                {
                    "source": f"operator:{src.id}",
                    "ok": False,
                    "items": 0,
                    "endpoint": src.url,
                    "error": f"{type(exc).__name__}: {str(exc)[:180]}",
                    "elapsed_s": round(time.monotonic() - started, 2),
                }
            )
    return items, health
