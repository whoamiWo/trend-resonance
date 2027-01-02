from datetime import UTC, datetime

from radar.core.models import Item, RepoGrowth, SourceHealth
from radar.output.site import build_site, md_to_html
from radar.storage.snapshots import append_snapshot, load_growth_snapshots


def test_snapshot_roundtrip_and_growth_loading(tmp_path):
    now = datetime(2027, 1, 1, tzinfo=UTC)
    growth = [RepoGrowth(repo="a/b", stars_total=100, delta_30d=42, daily=[("2026-12-31", 42)], forks=5)]
    path = append_snapshot(
        tmp_path / "snapshots",
        run_at=now,
        items=[Item(source="github", external_id="a/b", title="a/b", url="https://github.com/a/b")],
        growth=growth,
        health=[SourceHealth(source="github", ok=True, items=1)],
    )
    assert path.name == "2027-01-01.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3
    loaded = load_growth_snapshots(tmp_path, days=30)
    assert len(loaded) == 1
    assert loaded[0].repo == "a/b" and loaded[0].delta_30d == 42


def test_build_site_generates_index_and_rss(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "2027-01-01.md").write_text("# 中文开源日报\n\n### a/b\n证据链\n", encoding="utf-8")
    index, rss = build_site(reports, tmp_path / "site", repo_slug="who.github.io/radar")
    assert index.name == "index.html"
    assert "2027-01-01" in index.read_text(encoding="utf-8")
    body = rss.read_text(encoding="utf-8")
    assert "<rss version=\"2.0\">" in body
    assert "https://who.github.io/radar/reports/2027-01-01.html" in body
    assert (tmp_path / "site" / "reports" / "2027-01-01.md").exists()
    assert (tmp_path / "site" / "reports" / "2027-01-01.html").exists()
    assert "<h3>a/b</h3>" in (tmp_path / "site" / "reports" / "2027-01-01.html").read_text(encoding="utf-8")


def test_build_site_generates_weekly_digest(tmp_path):
    import json

    from radar.output.site import _weekly_key

    reports = tmp_path / "reports"
    reports.mkdir()
    op_item = {
        "operator": "中国移动", "region": "cn", "source_name": "china-mobile",
        "title": "移动动态", "url": "https://www.10086.cn/d1.html",
        "published_at": "2026-12-30T00:00:00+00:00",
    }
    day1 = {
        "resonance": [
            {"repo": "a/b", "repo_url": "https://github.com/a/b", "sources": ["github", "hackernews"],
             "delta_30d": 100, "score": 0.5},
        ],
        "github_only": [],
        "operators": {"items": [op_item]},
    }
    day2 = {
        "resonance": [],
        "github_only": [
            {"repo": "a/b", "repo_url": "https://github.com/a/b", "sources": ["github"],
             "delta_30d": 250, "score": 0.4},
            {"repo": "c/d", "repo_url": "https://github.com/c/d", "sources": ["github"],
             "delta_30d": 80, "score": 0.3},
        ],
        "operators": {"items": [op_item]},
    }
    for day, payload in (("2027-01-01", day1), ("2027-01-02", day2)):
        (reports / f"{day}.md").write_text(f"# 日报 {day}\n", encoding="utf-8")
        (reports / f"{day}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    index, _ = build_site(reports, tmp_path / "site")
    key = _weekly_key("2027-01-01")
    assert key == _weekly_key("2027-01-02")  # 同一 ISO 周
    weekly = tmp_path / "site" / "weekly" / f"{key}.html"
    assert weekly.exists()
    body = weekly.read_text(encoding="utf-8")
    assert "a/b" in body and "上榜 2 天" in body and "+250" in body
    assert body.count("移动动态") == 1  # 跨日去重
    assert "../reports/2027-01-01.html" in body
    assert "../index.html" in body  # 周报页位于 weekly/ 子目录，相对链接需带前缀
    index_body = index.read_text(encoding="utf-8")
    assert "周精选" in index_body and f"weekly/{key}.html" in index_body


def test_build_site_rss_uses_absolute_links_by_default(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "2027-01-01.md").write_text("# 日报\n", encoding="utf-8")
    _, rss = build_site(reports, tmp_path / "site")
    body = rss.read_text(encoding="utf-8")
    assert "https://whoamiwo.github.io/trend-resonance/reports/2027-01-01.html" in body
    assert "<link>reports/" not in body
    assert "<link>https://whoamiwo.github.io/trend-resonance</link>" in body


def test_md_to_html_escapes_and_rejects_js_links():
    out = md_to_html("# 标题\n\n[点我](javascript:alert(1)) 与 <script>x</script>\n\n- 项目 **加粗** `code`")
    assert "<h1>标题</h1>" in out
    assert '<a href="javascript:' not in out
    assert "&lt;script&gt;" in out
    assert "<strong>加粗</strong>" in out and "<code>code</code>" in out
