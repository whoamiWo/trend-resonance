"""静态发布落点：GitHub Pages 首页 + RSS，不新建 Web 应用。"""

from __future__ import annotations

import shutil
from datetime import UTC, datetime
from pathlib import Path

from radar.probe import ROOT


def build_site(
    reports_dir: Path | None = None,
    out_dir: Path | None = None,
    *,
    repo_slug: str = "",
) -> tuple[Path, Path]:
    reports = reports_dir or (ROOT / "data" / "reports")
    out = out_dir or (ROOT / "docs" / "site")
    out.mkdir(parents=True, exist_ok=True)
    # 把日报复制到 Pages 目录内，保证静态首页的相对链接可直接点开
    target_reports = out / "reports"
    target_reports.mkdir(parents=True, exist_ok=True)
    for src in reports.glob("????-??-??.md"):
        shutil.copy2(src, target_reports / src.name)
    files = sorted(target_reports.glob("????-??-??.md"), reverse=True)
    base = f"https://{repo_slug}" if repo_slug else ""

    index = [
        "# 中文开源日报 · 归档",
        "",
        "带证据链的中文开源趋势日报，由规则引擎每日生成，所有结论可指回具体数值与来源链接。",
        "",
        "订阅：[RSS](feed.xml)",
        "",
        "## 最近日报",
        "",
    ]
    for p in files[:60]:
        index.append(f"- [{p.stem}](reports/{p.name})")
    if not files:
        index.append("- 暂无日报，等待首次运行。")
    index += ["", "## 最新一期", ""]
    if files:
        body = files[0].read_text(encoding="utf-8")
        index.append(body)
    index_path = out / "index.md"
    index_path.write_text("\n".join(index) + "\n", encoding="utf-8")

    items = []
    for p in files[:20]:
        link = f"{base}/reports/{p.name}" if base else f"reports/{p.name}"
        items.append(
            f"    <item><title>中文开源日报 {p.stem}</title><link>{link}</link>"
            f"<guid>{link}</guid><pubDate>{p.stem}T00:00:00+08:00</pubDate></item>"
        )
    now = datetime.now(UTC).strftime("%a, %d %b %Y %H:%M:%S GMT")
    rss = "\n".join(
        [
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<rss version="2.0"><channel>',
            "<title>中文开源日报 · 带证据链的技术趋势</title>",
            f"<link>{base or 'https://github.com'}</link>",
            "<description>每天 3 条带 30 天真实日增星、社区原帖链接与风险标注的中文开源判断。</description>",
            f"<lastBuildDate>{now}</lastBuildDate>",
            *items,
            "</channel></rss>",
        ]
    )
    rss_path = out / "feed.xml"
    rss_path.write_text(rss + "\n", encoding="utf-8")
    return index_path, rss_path
