"""Day 0 探针：四源真实抓取、命中率测算、负例收集与共振簇统计。"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

import httpx
import yaml

from radar.core.models import ProbeResult
from radar.core.normalizer import extract_repo
from radar.sources import github, hackernews, juejin, v2ex
from radar.sources.base import SourceConfig, guard

ROOT = Path(__file__).resolve().parents[2]


def load_config() -> dict:
    return yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))


async def run_probe(token: str = "") -> ProbeResult:
    cfg = load_config()
    http = SourceConfig(token=token)
    gh_cfg = cfg["github"]
    hn_cfg = cfg["hackernews"]
    v2_cfg = cfg["v2ex"]
    jj_cfg = cfg["juejin"]

    async with httpx.AsyncClient(follow_redirects=True) as client:
        gh_items, gh_health = await guard(
            "github",
            "search/repositories",
            lambda: github.search_repos(client, http, gh_cfg["search_queries"], gh_cfg["per_query"]),
        )
        hn_items, hn_health = await guard(
            "hackernews",
            "search_by_date",
            lambda: hackernews.fetch_items(client, http, hn_cfg["lookback_days"], hn_cfg["hits"]),
        )
        v2_items, v2_health = await guard(
            "v2ex",
            ",".join(v2_cfg["feeds"]),
            lambda: v2ex.fetch_items(client, http, v2_cfg["feeds"]),
        )
        jj_items, jj_health = await guard(
            "juejin",
            jj_cfg["api"],
            lambda: juejin.fetch_items(client, http, jj_cfg["api"], jj_cfg["categories"], jj_cfg["type"]),
        )

        growth: list = []
        if gh_items:
            growth, gh_growth_health = await guard(
                "github",
                "repos/{owner}/{repo}/stargazers/history",
                lambda: github.fetch_growth(
                    client,
                    http,
                    [i.repo for i in gh_items if i.repo],
                    meta={i.repo: i for i in gh_items if i.repo},
                    window_days=cfg["window_days"],
                    limit=cfg["thresholds"]["candidate_repos"],
                    anomaly_daily_share=cfg["thresholds"]["anomaly_daily_share"],
                    anomaly_min_age_days=cfg["thresholds"]["anomaly_min_repo_age_days"],
                    low_fork_star_ratio=cfg["thresholds"]["low_fork_star_ratio"],
                ),
            )
            if gh_growth_health.ok:
                gh_health.items = len(growth)

    items = gh_items + hn_items + v2_items + jj_items
    extraction_hits = 0
    misses: list[dict] = []
    negatives: list[dict] = []
    by_repo: dict[str, set[str]] = defaultdict(set)
    for it in items:
        if it.repo:
            extraction_hits += 1
            by_repo[it.repo].add(it.source)
        else:
            _, candidates = extract_repo(f"{it.title} {it.snippet}", it.url)
            if candidates:
                negatives.append(
                    {
                        "source": it.source,
                        "title": it.title[:140],
                        "url": it.url,
                        "candidates": candidates[:5],
                        "reason": "候选 owner/repo 未通过白名单校验",
                    }
                )
            if it.source != "github":
                misses.append({"source": it.source, "title": it.title[:140], "url": it.url})

    clusters = [
        {"repo": repo, "sources": sorted(srcs), "multi_source": len(srcs)}
        for repo, srcs in sorted(by_repo.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        if len(srcs) >= 2 or repo.lower() in {g.repo for g in growth[:15]}
    ]

    return ProbeResult(
        run_at=datetime.now(UTC),
        items=items,
        growth=growth,
        health=[gh_health, hn_health, v2_health, jj_health],
        extraction_hits=extraction_hits,
        extraction_misses=misses,
        negative_samples=negatives[:40],
        clusters=clusters[:50],
    )


def save_probe(result: ProbeResult, out_dir: Path | None = None) -> Path:
    out = out_dir or (ROOT / "data" / "probe")
    out.mkdir(parents=True, exist_ok=True)
    day = datetime.now(UTC).date().isoformat()
    path = out / f"probe-{day}.json"
    path.write_text(json.dumps(result.model_dump(mode="json"), ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "health.md").write_text(render_health(result), encoding="utf-8")
    return path


def render_health(result: ProbeResult) -> str:
    lines = ["# Day 0 探针健康度报告", "", f"采集时间（UTC）：{result.run_at.isoformat()}", "", "## 四源实测", ""]
    lines.append("| 源 | 状态 | 条目 | 耗时(s) | 端点/错误 |")
    lines.append("|---|---|---|---|---|")
    for h in result.health:
        detail = h.endpoint if h.ok else h.error
        lines.append(f"| {h.source} | {'OK' if h.ok else 'FAIL'} | {h.items} | {h.elapsed_s} | {detail[:90]} |")
    community = [i for i in result.items if i.source != "github"]
    hits = sum(1 for i in community if i.repo)
    lines += [
        "",
        "## 共振命中率（核心风险指标）",
        "",
        f"- 社区条目总数：{len(community)}（HN / V2EX / 掘金）",
        f"- 成功抽取 owner/repo：{hits}（{hits / max(len(community), 1):.1%}）",
        f"- 负例候选样本：{len(result.negative_samples)}",
        f"- 多源共振簇数：{sum(1 for c in result.clusters if c['multi_source'] >= 2)}",
        "- GitHub 30 天增星 Top 5："
        + "、".join(f"{g.repo}(+{g.delta_30d})" for g in result.growth[:5]),
        "",
        "## 判定",
        "",
    ]
    multi = sum(1 for c in result.clusters if c["multi_source"] >= 2)
    if hits == 0 or multi == 0:
        lines.append("中文社区 owner/repo 共振稀疏：启用主题关键词补充键，避免「共振 Top 10」空栏。")
    else:
        lines.append("存在可复核的跨源共振簇，可继续按原定位推进样板日报。")
    return "\n".join(lines) + "\n"
