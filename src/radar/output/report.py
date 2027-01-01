"""规则驱动的中文日报：头版 3 条判断 + 四栏互斥榜单 + 证据链与健康度。"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from radar.core.models import OperatorItem, SourceHealth
from radar.core.ranker import RankedReport, ScoredCluster
from radar.output.samples import sparkline


def _operator_section(items: list[OperatorItem]) -> list[str]:
    if not items:
        return ["## 运营商动态（国内四大 + 国际）", "", "今日无运营商动态。", ""]
    out = ["## 运营商动态（国内四大 + 国际）", ""]
    for region, label in (("cn", "国内运营商"), ("global", "国际运营商")):
        out += [f"### {label}", ""]
        rows = [it for it in items if it.region == region]
        if not rows:
            out += ["- 今日无该组动态。", ""]
            continue
        for it in rows:
            date = it.published_at.date().isoformat() if it.published_at else "未知日期"
            src = f"{it.operator}" + (f"/{it.source_name}" if it.source_name and it.source_name != it.operator else "")
            out.append(f"- [{it.title}]({it.url})（{src}，{date}）")
        out.append("")
    return out


def _card(s: ScoredCluster, lead: str = "") -> str:
    c = s.cluster
    g = c.growth
    if g is None:
        return ""
    flags = "；".join(g.anomaly_flags) if g.anomaly_flags else "未见明显异常围栏命中"
    sources = "、".join(c.sources)
    repo_url = f"https://github.com/{c.repo}"
    lines = [
        f"### [{c.repo}]({repo_url}) · 多源×{c.multi_source}",
        "",
    ]
    if lead:
        lines += [f"**导读**：{lead}", ""]
    lines += [
        f"- 30 天真实增星 **+{g.delta_30d}**（当前 {g.stars_total} stars / {g.forks} forks）",
        f"- 日增星曲线：`{sparkline(g.daily)}` · 增速分位 {s.growth_percentile} · 互动分位 {s.community_percentile}",
        f"- 命中源：{sources} · 共振分 {s.score}",
        f"- 风险标注：{flags}",
        f"- 证据：[30 天逐日 Star 历史](https://api.github.com/repos/{c.repo}/stargazers/history) · [GitHub 仓库]({repo_url})",
    ]
    for it in c.items:
        if it.source != "github":
            lines.append(f"- 原帖（{it.source}，互动 {it.interaction}）：[{it.title[:60]}]({it.url})")
    lines.append("")
    return "\n".join(lines)


def _section(title: str, rows: list[ScoredCluster], empty_note: str) -> list[str]:
    out = ["## " + title, ""]
    if not rows:
        out += [empty_note, ""]
        return out
    for i, s in enumerate(rows, 1):
        c = s.cluster
        assert c.growth is not None
        flag = " · ⚠ " + "；".join(c.growth.anomaly_flags) if c.growth.anomaly_flags else ""
        hn = " · 已有 HN 讨论" if "hackernews" in c.sources else ""
        out.append(
            f"{i}. [{c.repo}](https://github.com/{c.repo}) 多源×{c.multi_source}"
            f" (+{c.growth.delta_30d} / 分位 {s.growth_percentile}){hn}{flag}"
        )
    out.append("")
    return out


def render_markdown(
    report: RankedReport,
    health: list[SourceHealth],
    *,
    run_at: datetime,
    days: int,
    top_n: int,
    leads: dict[str, str] | None = None,
) -> str:
    leads = leads or {}
    lines = [
        "# 中文开源日报 · 带证据链的技术趋势",
        "",
        f"采集时间：{run_at.isoformat()} · 窗口：近 {days} 天 · 分栏上限：{top_n}",
        "",
        "> 规则引擎生成，所有结论可指回具体数值与来源链接；异常只标注、不静默过滤。周边界不保证严格对齐 UTC。",
        "",
        "## 今日 3 条判断",
        "",
    ]
    headline = (report.resonance + report.github_only)[:3]
    if headline:
        for s in headline:
            lines.append(_card(s, leads.get(s.cluster.repo, "")))
    else:
        lines += ["今日无可复核的高增星仓库，不输出判断。", ""]

    lines += _section(
        "共振 Top（GitHub 增速 × 社区）",
        report.resonance,
        "今日无跨源共振簇：社区抽出的仓库与增速候选集无重叠，详见数据健康度。",
    )
    lines += _section(
        "GitHub 独立增速榜",
        report.github_only,
        "今日无独立增速条目。",
    )
    lines += ["## 中文社区热议（无 GitHub 关联，趋势背景）", ""]
    if report.topics:
        for t in report.topics:
            lines += [f"### {t.keyword}（{t.count} 条）", ""]
            for it in t.items:
                lines.append(f"- [{it.title}]({it.url})（{it.source}，互动 {it.interaction}）")
            lines.append("")
    else:
        lines += ["- 今日无中文社区热议条目。", ""]
    lines += _section(
        "异常 / 降权标注区",
        report.anomaly,
        "今日无围栏命中的可讨论仓库。",
    )
    lines += _operator_section(report.operator_items)
    lines += ["## 数据健康度", ""]
    for h in health + report.operator_health:
        note = (
            f" ⚠ 覆盖偏低（<{h.min_items} 条，源页面可能改版或反爬收紧）"
            if h.ok and h.min_items and h.items < h.min_items
            else ""
        )
        lines.append(
            f"- {h.source}: {'OK' if h.ok else 'FAIL'} · {h.items} 条 · {h.elapsed_s}s{note}"
            + (f" · {h.error[:120]}" if h.error else "")
        )
    lines += [
        "",
        "## 复现方式",
        "",
        "`PYTHONPATH=src python3 -m radar run --days 30 --top 10 --no-llm`",
        "",
    ]
    return "\n".join(lines)


def render_payload(
    report: RankedReport,
    health: list[SourceHealth],
    *,
    run_at: datetime,
    days: int,
    top_n: int,
    leads: dict[str, str] | None = None,
) -> dict:
    def serialize(rows: list[ScoredCluster]) -> list[dict]:
        return [
            {
                "repo": s.cluster.repo,
                "repo_url": f"https://github.com/{s.cluster.repo}",
                "sources": s.cluster.sources,
                "multi_source": s.cluster.multi_source,
                "score": s.score,
                "growth_percentile": s.growth_percentile,
                "community_percentile": s.community_percentile,
                "delta_30d": s.cluster.growth.delta_30d if s.cluster.growth else 0,
                "stars_total": s.cluster.growth.stars_total if s.cluster.growth else 0,
                "anomaly_flags": s.cluster.growth.anomaly_flags if s.cluster.growth else [],
                "evidence": [i.url for i in s.cluster.items],
                "lead": (leads or {}).get(s.cluster.repo, ""),
            }
            for s in rows
        ]

    return {
        "run_at": run_at.isoformat(),
        "days": days,
        "top_n": top_n,
        "health": [h.model_dump() for h in health],
        "resonance": serialize(report.resonance),
        "github_only": serialize(report.github_only),
        "anomaly": serialize(report.anomaly),
        "topics": [
            {
                "keyword": t.keyword,
                "count": t.count,
                "evidence": [i.url for i in t.items],
                "items": [
                    {"title": i.title, "url": i.url, "source": i.source, "interaction": i.interaction}
                    for i in t.items
                ],
            }
            for t in report.topics
        ],
        "operators": {
            "items": [
                {
                    "operator": it.operator,
                    "region": it.region,
                    "source_name": it.source_name,
                    "title": it.title,
                    "url": it.url,
                    "published_at": it.published_at.isoformat() if it.published_at else None,
                }
                for it in report.operator_items
            ],
            "health": [h.model_dump() for h in report.operator_health],
        },
    }


def save_report(
    report: RankedReport,
    health: list[SourceHealth],
    out_dir: Path,
    *,
    run_at: datetime | None = None,
    days: int = 30,
    top_n: int = 10,
    leads: dict[str, str] | None = None,
) -> tuple[Path, Path]:

    now = run_at or datetime.now(UTC)
    out_dir.mkdir(parents=True, exist_ok=True)
    day = now.date().isoformat()
    md_path = out_dir / f"{day}.md"
    json_path = out_dir / f"{day}.json"
    md_path.write_text(
        render_markdown(report, health, run_at=now, days=days, top_n=top_n, leads=leads),
        encoding="utf-8",
    )
    json_path.write_text(
        json.dumps(render_payload(report, health, run_at=now, days=days, top_n=top_n, leads=leads),
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return md_path, json_path
