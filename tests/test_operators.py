"""运营商动态采集器离线测试：五类源解析、链接补齐、失败隔离与日报渲染。"""

import asyncio
from datetime import UTC, datetime

import httpx

from radar.core.models import OperatorItem, SourceHealth
from radar.core.ranker import RankedReport
from radar.output.report import render_markdown
from radar.sources.operators import (
    OperatorSource,
    _parse_html,
    _parse_json,
    _parse_rss,
    _parse_ssr,
    fetch_all,
)

MOBILE_CFG = {
    "id": "china-mobile", "label": "中国移动", "region": "cn", "type": "json",
    "url": "https://www.10086.cn/x.json", "list_path": "cData.list",
    "fields": {"title": "mainTitle", "url": "detail_href", "date": "publishTime"}, "limit": 5,
}
UNICOM_CFG = {
    "id": "china-unicom", "label": "中国联通", "region": "cn", "type": "ssr",
    "url": "https://www.chinaunicom.com.cn/43/menu01/1/column01",
    "article_url_template": "https://www.chinaunicom.com.cn/43/menu01/1/column01?id={article_id}",
    "limit": 5,
}
C114_CFG = {"id": "c114", "label": "C114", "region": "cn", "type": "rss",
            "url": "https://www.c114.com.cn/rss/rss_news_21.xml", "encoding": "gb2312", "limit": 5}
NTT_CFG = {"id": "ntt", "label": "NTT", "region": "global", "type": "rdf",
           "url": "https://group.ntt/en/rss.rdf", "limit": 5}
CBN_CFG = {"id": "china-cbn", "label": "中国广电", "region": "cn", "type": "html",
           "url": "https://www.cbn.cn/", "link_pattern": "/art/", "limit": 5}


def _test_source(cfg: dict) -> OperatorSource:
    return OperatorSource.model_validate(cfg)


def test_parse_json_mobile():
    payload = {"cData": {"list": [
        {"mainTitle": "井下最险的活儿搬到地面干", "detail_href": "/aboutus/news/detail_56598.html",
         "publishTime": "2026-12-30", "source": "人民邮电报"},
    ]}}
    items = _parse_json(_test_source(MOBILE_CFG), payload)
    assert len(items) == 1
    it = items[0]
    assert it.title == "井下最险的活儿搬到地面干"
    assert it.url == "https://www.10086.cn/aboutus/news/detail_56598.html"
    assert it.published_at is not None and it.published_at.year == 2026
    assert it.operator == "中国移动" and it.region == "cn"


def test_parse_rss_gb2312():
    xml = (
        '<?xml version="1.0" encoding="gb2312"?><rss version="2.0"><channel>'
        "<item><title>中国电信发布算力网络白皮书</title>"
        "<link>https://www.c114.com.cn/news/1.html</link>"
        "<pubDate>Tue, 30 Dec 2026 08:00:00 +0800</pubDate></item>"
        "</channel></rss>"
    )
    items = _parse_rss(_test_source(C114_CFG), xml)
    assert len(items) == 1
    assert "算力网络" in items[0].title
    assert items[0].published_at is not None and items[0].published_at.year == 2026


def test_parse_rdf_ntt():
    xml = (
        '<?xml version="1.0"?><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" '
        'xmlns="http://purl.org/rss/1.0/" xmlns:dc="http://purl.org/dc/elements/1.1/">'
        "<item><title>NTT announces new research center</title>"
        "<link>https://group.ntt/en/newsrelease/2027/01/01a.html</link>"
        "<dc:date>2027-01-01T00:00:00+09:00</dc:date></item></rdf:RDF>"
    )
    items = _parse_rss(_test_source(NTT_CFG), xml)
    assert len(items) == 1
    assert items[0].region == "global"
    assert items[0].published_at is not None and items[0].published_at.year == 2027


def test_parse_ssr_unicom():
    text = (
        'articleList:{articleId:"777e6de8-7f33-4180-8471-c8cd850aac71",'
        'title:"中国联通发布2026年绿色发展报告",summary:"x",isTop:d,linkUrl:b,onlineTime:1798686058944,'
        'coverImageUrl:j},{articleId:"eb8f7475-cf38-474b-a7a9-308e1f6894a7",'
        'title:"算力筑基，联通长三角\\u20142026上海站侧记",onlineTime:1797837789571}'
    )
    items = _parse_ssr(_test_source(UNICOM_CFG), text)
    assert len(items) == 2
    assert items[0].title == "中国联通发布2026年绿色发展报告"
    assert items[0].url.endswith("column01?id=777e6de8-7f33-4180-8471-c8cd850aac71")
    assert items[1].title.startswith("算力筑基，联通长三角")
    assert items[0].published_at is not None


def test_parse_html_cbn_dates():
    html = '<a href="/art/2026/1/22/art_268_48345.html">中国广电召开2026年度工作会议</a>' \
           '<a href="/col/col97/index.html">栏目页不应命中</a>'
    items = _parse_html(_test_source(CBN_CFG), html)
    assert len(items) == 1
    assert items[0].title == "中国广电召开2026年度工作会议"
    assert items[0].published_at is not None and items[0].published_at.month == 1


def test_fetch_all_isolates_single_source_failure():
    def handler(req: httpx.Request) -> httpx.Response:
        if "c114.com.cn" in str(req.url):
            return httpx.Response(503)
        return httpx.Response(200, json={"cData": {"list": [
            {"mainTitle": "移动动态", "detail_href": "/d1.html", "publishTime": "2026-12-30"}]}})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await fetch_all(client, [MOBILE_CFG, C114_CFG], _cfg())

    items, health = asyncio.run(run())
    assert len(items) == 1 and items[0].operator == "中国移动"
    ok_h = next(h for h in health if h["source"] == "operator:china-mobile")
    fail_h = next(h for h in health if h["source"] == "operator:c114")
    assert ok_h["ok"] and ok_h["items"] == 1
    assert not fail_h["ok"] and "HTTPStatusError" in fail_h["error"]


def _cfg():
    from radar.sources.base import SourceConfig
    return SourceConfig()


def test_report_renders_operator_section_full_links():
    report = RankedReport(operator_items=[
        OperatorItem(operator="中国移动", region="cn", source_name="china-mobile",
                     title="移动动态标题", url="https://www.10086.cn/d1.html",
                     published_at=None),
        OperatorItem(operator="NTT集团", region="global", source_name="ntt",
                     title="NTT news", url="https://group.ntt/en/n1.html"),
    ])
    md = render_markdown(report, [], run_at=datetime.now(UTC), days=30, top_n=5)
    assert "## 运营商动态（国内四大 + 国际）" in md
    assert "[移动动态标题](https://www.10086.cn/d1.html)" in md
    assert "（NTT集团/ntt，未知日期）" in md


def test_report_operator_section_empty():
    report = RankedReport()
    md = render_markdown(report, [], run_at=datetime.now(UTC), days=30, top_n=5)
    assert "今日无运营商动态" in md


def test_operator_health_merges_into_health_section():
    report = RankedReport(operator_health=[
        SourceHealth(source="operator:china-mobile", ok=False, error="boom"),
        SourceHealth(source="operator:verizon", ok=True, items=1, min_items=3),
        SourceHealth(source="operator:c114", ok=True, items=20, min_items=3),
    ])
    health = [SourceHealth(source="github", ok=True)]
    md = render_markdown(report, health, run_at=datetime.now(UTC), days=30, top_n=5)
    assert "operator:china-mobile: FAIL" in md
    assert "operator:verizon: OK · 1 条" in md and "⚠ 覆盖偏低" in md
    assert "operator:c114: OK · 20 条" in md and md.count("⚠ 覆盖偏低") == 1
