"""静态发布落点：GitHub Pages 首页 + RSS，不新建 Web 应用。"""

from __future__ import annotations

import html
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
    # Pages 发布目录为 /docs，首页必须是 index.html（不依赖 Jekyll 渲染 .md）
    out = out_dir or (ROOT / "docs")
    out.mkdir(parents=True, exist_ok=True)
    target_reports = out / "reports"
    target_reports.mkdir(parents=True, exist_ok=True)
    for src in reports.glob("????-??-??.md"):
        shutil.copy2(src, target_reports / src.name)
    files = sorted(target_reports.glob("????-??-??.md"), reverse=True)
    base = f"https://{repo_slug}" if repo_slug else ""

    archive = "\n".join(
        f'<li><a href="reports/{p.name}">{p.stem}</a></li>' for p in files[:60]
    ) or "<li>暂无日报，等待首次运行。</li>"
    latest = (
        f"<pre>{html.escape(files[0].read_text(encoding='utf-8'))}</pre>" if files else "<p>暂无日报。</p>"
    )
    index_html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>中文开源日报 · 带证据链的技术趋势</title>
<style>
body{{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;max-width:860px;margin:32px auto;padding:0 16px;line-height:1.65;color:#1f2937}}
h1{{font-size:1.6rem}} a{{color:#0b62b3}} pre{{white-space:pre-wrap;word-break:break-word;background:#f6f8fa;padding:16px;border-radius:8px;font-size:14px}}
nav{{background:#f6f8fa;padding:12px 16px;border-radius:8px;margin:16px 0}}
</style></head><body>
<h1>中文开源日报 · 带证据链的技术趋势</h1>
<p>规则引擎每日生成，所有结论可指回真实数值与来源链接。 <a href="feed.xml">订阅 RSS</a></p>
<nav><strong>最近日报</strong><ul>{archive}</ul></nav>
<h2>最新一期</h2>{latest}
</body></html>
"""
    index_path = out / "index.html"
    index_path.write_text(index_html, encoding="utf-8")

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
            f"<link>{base or 'https://github.com/whoamiWo/trend-resonance'}</link>",
            "<description>每天 3 条带 30 天真实日增星、社区原帖链接与风险标注的中文开源判断。</description>",
            f"<lastBuildDate>{now}</lastBuildDate>",
            *items,
            "</channel></rss>",
        ]
    )
    rss_path = out / "feed.xml"
    rss_path.write_text(rss + "\n", encoding="utf-8")
    return index_path, rss_path
