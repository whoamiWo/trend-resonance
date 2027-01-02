"""静态发布落点：仿 ruanyf/weekly 的极简编辑风首页 + 单期阅读页 + RSS。"""

from __future__ import annotations

import html
import json
import re
import shutil
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from radar.probe import ROOT

CSS = """
:root{--ink:#1a1a1a;--muted:#6b7280;--line:#e5e7eb;--accent:#0b62b3;--bg:#fff;--soft:#f7f8fa}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
 font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;
 font-size:16px;line-height:1.85;-webkit-font-smoothing:antialiased}
main{max-width:760px;margin:0 auto;padding:48px 20px 96px}
header{border-bottom:1px solid var(--line);padding-bottom:24px;margin-bottom:32px}
h1{font-size:1.9rem;line-height:1.35;margin:0 0 10px;letter-spacing:-.01em}
h2{font-size:1.25rem;margin:40px 0 16px;padding-bottom:6px;border-bottom:1px solid var(--line)}
h3{font-size:1.05rem;margin:28px 0 10px}
p{margin:12px 0}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
.tagline{color:var(--muted);font-size:.95rem;margin:0}
.meta{color:var(--muted);font-size:.85rem;margin:8px 0 0}
nav.archive{background:var(--soft);border-radius:6px;padding:16px 20px;margin:24px 0 40px}
nav.archive h2{border:0;margin:0 0 12px;font-size:1rem;padding:0}
.year{font-weight:700;margin:18px 0 4px}
.month{color:var(--muted);font-size:.9rem;margin:10px 0 4px}
nav.archive ul{list-style:none;padding:0;margin:0 0 12px}
nav.archive li{margin:4px 0}
blockquote{margin:16px 0;padding:10px 16px;border-left:3px solid var(--line);color:var(--muted);font-size:.92rem}
code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;background:var(--soft);padding:1px 5px;border-radius:4px;font-size:.88em}
ul,ol{padding-left:1.4em}
li{margin:6px 0}
hr{border:0;border-top:1px solid var(--line);margin:32px 0}
footer{color:var(--muted);font-size:.85rem;border-top:1px solid var(--line);margin-top:48px;padding-top:16px}
"""

LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
ORDERED_RE = re.compile(r"^\d+\.\s")
BOLD_RE = re.compile(r"\*\*([^*]+)\*\*")
CODE_RE = re.compile(r"`([^`]+)`")


def _inline(text: str) -> str:
    s = html.escape(text)
    s = LINK_RE.sub(lambda m: f'<a href="{html.escape(m.group(2), quote=True)}">{m.group(1)}</a>', s)
    s = BOLD_RE.sub(r"<strong>\1</strong>", s)
    s = CODE_RE.sub(r"<code>\1</code>", s)
    return s


def md_to_html(md: str) -> str:
    """仅覆盖日报实际使用的 Markdown 结构；先转义再套标签，拒绝非 http(s) 链接。"""
    out: list[str] = []
    in_list: str | None = None
    for raw in md.splitlines():
        line = raw.rstrip()
        if not line.strip():
            if in_list:
                out.append(f"</{in_list}>")
                in_list = None
            continue
        if line.startswith("### "):
            if in_list:
                out.append(f"</{in_list}>")
                in_list = None
            out.append(f"<h3>{_inline(line[4:])}</h3>")
        elif line.startswith("## "):
            if in_list:
                out.append(f"</{in_list}>")
                in_list = None
            out.append(f"<h2>{_inline(line[3:])}</h2>")
        elif line.startswith("# "):
            if in_list:
                out.append(f"</{in_list}>")
                in_list = None
            out.append(f"<h1>{_inline(line[2:])}</h1>")
        elif line.startswith("> "):
            if in_list:
                out.append(f"</{in_list}>")
                in_list = None
            out.append(f"<blockquote>{_inline(line[2:])}</blockquote>")
        elif ORDERED_RE.match(line):
            if in_list != "ol":
                if in_list:
                    out.append(f"</{in_list}>")
                out.append("<ol>")
                in_list = "ol"
            out.append(f"<li>{_inline(ORDERED_RE.sub('', line))}</li>")
        elif line.startswith("- "):
            if in_list != "ul":
                if in_list:
                    out.append(f"</{in_list}>")
                out.append("<ul>")
                in_list = "ul"
            out.append(f"<li>{_inline(line[2:])}</li>")
        else:
            if in_list:
                out.append(f"</{in_list}>")
                in_list = None
            out.append(f"<p>{_inline(line)}</p>")
    if in_list:
        out.append(f"</{in_list}>")
    return "\n".join(out)


def _page(title: str, body: str, subtitle: str = "", prefix: str = "") -> str:
    sub = f'<p class="tagline">{html.escape(subtitle)}</p>' if subtitle else ""
    return (
        "<!doctype html>\n<html lang=\"zh-CN\"><head><meta charset=\"utf-8\" />\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />\n"
        f"<title>{html.escape(title)}</title>\n<style>{CSS}</style></head><body><main>\n"
        f"<header><h1>{html.escape(title)}</h1>{sub}"
        f'<p class="meta"><a href="{prefix}index.html">← 返回归档首页</a> · '
        f'<a href="{prefix}feed.xml">RSS 订阅</a></p></header>\n'
        f"{body}\n<footer>带证据链的中文开源日报 · 规则引擎生成 · 数据来源：GitHub / HN / V2EX / 掘金 / 运营商官方与 C114</footer>\n"
        "</main></body></html>\n"
    )


def _issue_title(day: str, reports_dir: Path) -> str:
    js = reports_dir / f"{day}.json"
    if js.exists():
        try:
            data = json.loads(js.read_text(encoding="utf-8"))
            top = data.get("resonance") or []
            if top:
                repo = top[0]["repo"]
                sources = "+".join(top[0].get("sources", []))
                return f"多源共振：{repo}（{sources}）"
            return "今日无共振：社区讨论与增速榜零交集"
        except (ValueError, KeyError, TypeError):
            pass
    return f"中文开源日报 {day}"


DEFAULT_SITE_BASE = "https://whoamiwo.github.io/trend-resonance"


def _weekly_key(day: str) -> str:
    iso = datetime.strptime(day, "%Y-%m-%d").date().isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def _weekly_label(key: str) -> str:
    year, week = key.split("-W")
    return f"{year} 年第 {int(week)} 周"


def _weekly_body(entries: list[tuple[str, dict]]) -> str:
    repos: dict[str, dict] = {}
    ops: dict[str, dict] = {}
    for day, data in entries:
        for row in (data.get("resonance") or []) + (data.get("github_only") or []):
            rec = repos.setdefault(
                row["repo"],
                {
                    "repo": row["repo"],
                    "url": row.get("repo_url") or f"https://github.com/{row['repo']}",
                    "days": set(),
                    "peak": 0,
                    "sources": set(),
                },
            )
            rec["days"].add(day)
            rec["peak"] = max(rec["peak"], int(row.get("delta_30d") or 0))
            rec["sources"].update(row.get("sources") or [])
        for it in (data.get("operators") or {}).get("items", []):
            ops.setdefault(it["url"], it)

    ranked = sorted(repos.values(), key=lambda r: (len(r["days"]), r["peak"]), reverse=True)[:5]
    out = ["<h2>本周 Top 5（按上榜天数与增星峰值）</h2>"]
    if ranked:
        out.append("<ol>")
        for r in ranked:
            srcs = "、".join(sorted(r["sources"])) or "github"
            out.append(
                f'<li><a href="{html.escape(r["url"], quote=True)}">{html.escape(r["repo"])}</a>'
                f' · 上榜 {len(r["days"])} 天 · 30 天增星峰值 +{r["peak"]}'
                f' · 命中源：{html.escape(srcs)}</li>'
            )
        out.append("</ol>")
    else:
        out.append("<p>本周无可复核的高增星仓库。</p>")

    out.append("<h2>运营商要闻</h2>")
    if ops:
        for region, label in (("cn", "国内运营商"), ("global", "国际运营商")):
            rows = [it for it in ops.values() if it.get("region") == region]
            rows.sort(key=lambda it: it.get("published_at") or "", reverse=True)
            if not rows:
                continue
            out.append(f"<h3>{label}</h3><ul>")
            for it in rows[:15]:
                date = (it.get("published_at") or "")[:10] or "未知日期"
                out.append(
                    f'<li><a href="{html.escape(it["url"], quote=True)}">{html.escape(it["title"])}</a>'
                    f'（{html.escape(it.get("operator", ""))}，{date}）</li>'
                )
            out.append("</ul>")
        out.append('<p class="meta">每类取最近 15 条，全量见每日日报。</p>')
    else:
        out.append("<p>本周无运营商动态。</p>")

    out.append("<h2>本周日报</h2><ul>")
    for day, _ in reversed(entries):
        out.append(f'<li><a href="../reports/{day}.html">{day}</a></li>')
    out.append("</ul>")
    return "\n".join(out)


def _build_weekly(reports: Path, out: Path) -> list[str]:
    """把同一 ISO 周的日报 JSON 聚合为周精选页；返回已生成的周 key（新→旧）。"""
    weeks: dict[str, list[tuple[str, dict]]] = defaultdict(list)
    for js in sorted(reports.glob("????-??-??.json")):
        try:
            data = json.loads(js.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        weeks[_weekly_key(js.stem)].append((js.stem, data))
    out_dir = out / "weekly"
    keys: list[str] = []
    for key, entries in sorted(weeks.items(), reverse=True):
        entries.sort(key=lambda e: e[0])
        days = [d for d, _ in entries]
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{key}.html").write_text(
            _page(
                f"{_weekly_label(key)} · 中文开源周报",
                _weekly_body(entries),
                f"{days[0]} 至 {days[-1]} · 覆盖 {len(days)} 期日报",
                prefix="../",
            ),
            encoding="utf-8",
        )
        keys.append(key)
    return keys


def build_site(
    reports_dir: Path | None = None,
    out_dir: Path | None = None,
    *,
    repo_slug: str = "",
) -> tuple[Path, Path]:
    reports = reports_dir or (ROOT / "data" / "reports")
    out = out_dir or (ROOT / "docs")
    out.mkdir(parents=True, exist_ok=True)
    target_reports = out / "reports"
    target_reports.mkdir(parents=True, exist_ok=True)
    for src in reports.glob("????-??-??.md"):
        shutil.copy2(src, target_reports / src.name)
        md = src.read_text(encoding="utf-8")
        (target_reports / f"{src.stem}.html").write_text(
            _page(_issue_title(src.stem, reports), md_to_html(md)), encoding="utf-8"
        )
    files = sorted(target_reports.glob("????-??-??.md"), reverse=True)
    # RSS 阅读器要求绝对链接：未显式传入时回落到本项目的 Pages 地址，避免产出相对链接
    base = f"https://{repo_slug}" if repo_slug else DEFAULT_SITE_BASE
    weekly_keys = _build_weekly(reports, out)

    by_month: dict[tuple[str, str], list[Path]] = defaultdict(list)
    for p in files:
        by_month[(p.stem[:4], p.stem[5:7])].append(p)
    years: dict[str, list[tuple[str, list[Path]]]] = defaultdict(list)
    for (year, month), items in sorted(by_month.items(), reverse=True):
        years[year].append((month, items))

    archive = ["<nav class=\"archive\"><h2>往期归档</h2>"]
    for year, months in sorted(years.items(), reverse=True):
        archive.append(f'<div class="year">{year}</div>')
        for month, items in months:
            archive.append(f'<div class="month">{int(month)} 月</div><ul>')
            for p in items:
                archive.append(
                    f'<li><a href="reports/{p.stem}.html">'
                    f'{html.escape(_issue_title(p.stem, reports))}</a> '
                    f'<span class="meta">({p.stem})</span></li>'
                )
            archive.append("</ul>")
    if not files:
        archive.append("<p>暂无日报，等待首次运行。</p>")
    archive.append("</nav>")

    if files:
        # 首页已用 h1 展示站名，嵌入最新一期时去掉重复的顶层标题
        latest_md = files[0].read_text(encoding="utf-8").split("\n", 1)[1]
        latest = md_to_html(latest_md)
    else:
        latest = "<p>暂无日报。</p>"
    subtitle = "记录每天真实增长、且正在被技术社区讨论的开源项目。每天 08:00 更新，所有结论可指回具体数值与原帖链接。"
    weekly_nav = ""
    if weekly_keys:
        rows = "\n".join(
            f'<li><a href="weekly/{k}.html">{html.escape(_weekly_label(k))} · 中文开源周报</a></li>'
            for k in weekly_keys
        )
        weekly_nav = f'<nav class="archive"><h2>周精选</h2><ul>{rows}</ul></nav>\n'
    index_html = _page(
        "中文开源日报",
        '<p><a href="feed.xml">订阅 RSS</a> · <a href="https://github.com/whoamiWo/trend-resonance">开源仓库与数据归档</a></p>\n'
        + weekly_nav
        + "\n".join(archive)
        + ("<hr />\n<h2>最新一期</h2>\n" + latest if files else ""),
        subtitle=subtitle,
    )
    # 首页的返回链接指向自身无意义，去掉
    index_html = index_html.replace(
        '<a href="index.html">← 返回归档首页</a> · ', ""
    )
    index_path = out / "index.html"
    index_path.write_text(index_html, encoding="utf-8")

    items = []
    for p in files[:30]:
        link = f"{base}/reports/{p.stem}.html"
        items.append(
            f"    <item><title>{html.escape(_issue_title(p.stem, reports))}</title><link>{link}</link>"
            f"<guid>{link}</guid><pubDate>{p.stem}T08:00:00+08:00</pubDate></item>"
        )
    now = datetime.now(UTC).strftime("%a, %d %b %Y %H:%M:%S GMT")
    rss = "\n".join(
        [
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<rss version="2.0"><channel>',
            "<title>中文开源日报 · 带证据链的技术趋势</title>",
            f"<link>{base}</link>",
            "<description>每天 3 条带 30 天真实日增星、社区原帖链接与风险标注的中文开源判断。</description>",
            f"<lastBuildDate>{now}</lastBuildDate>",
            *items,
            "</channel></rss>",
        ]
    )
    rss_path = out / "feed.xml"
    rss_path.write_text(rss + "\n", encoding="utf-8")
    return index_path, rss_path
