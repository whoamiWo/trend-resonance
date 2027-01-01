"""端到端管线：四源采集 → 社区反哺候选集 → 真实增速 → 共振排序 → 中文日报。"""

from __future__ import annotations

import asyncio
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import httpx

from radar.core.models import Item, SourceHealth
from radar.core.ranker import rank
from radar.core.resonance import build_clusters, keyword_topics
from radar.core.summary import LLMConfig, generate_leads
from radar.output.report import save_report
from radar.probe import ROOT, load_config
from radar.sources import github, hackernews, juejin, operators, v2ex
from radar.sources.base import SourceConfig, guard
from radar.storage.snapshots import append_snapshot


async def run_pipeline(
    *,
    days: int = 30,
    top_n: int = 10,
    token: str = "",
    out_dir: Path | None = None,
    client: httpx.AsyncClient | None = None,
    llm: LLMConfig | None = None,
) -> tuple[Path, Path, list[SourceHealth]]:
    cfg = load_config()
    http = SourceConfig(token=token)
    gh_cfg, hn_cfg, v2_cfg, jj_cfg = cfg["github"], cfg["hackernews"], cfg["v2ex"], cfg["juejin"]
    th = cfg["thresholds"]
    now = datetime.now(UTC)

    owned_client = client is None
    client = client or httpx.AsyncClient(follow_redirects=True)
    op_client = client
    try:
        if owned_client:
            # 10086 等运营商站点需要 legacy TLS 重协商，与主采集客户端隔离
            op_client = operators.make_client()
        op_sources = cfg.get("operators", [])
        gh_items, gh_health = await guard(
            "github", "search/repositories",
            lambda: github.search_repos(client, http, gh_cfg["search_queries"], gh_cfg["per_query"]),
        )
        hn_items, hn_health = await guard(
            "hackernews", "search_by_date",
            lambda: hackernews.fetch_items(client, http, hn_cfg["lookback_days"], hn_cfg["hits"]),
        )
        v2_items, v2_health = await guard(
            "v2ex", ",".join(v2_cfg["feeds"]),
            lambda: v2ex.fetch_items(client, http, v2_cfg["feeds"]),
        )
        jj_items, jj_health = await guard(
            "juejin", jj_cfg["api"],
            lambda: juejin.fetch_items(client, http, jj_cfg["api"], jj_cfg["categories"], jj_cfg["type"]),
        )

        # 关键修正（Day 0 发现）：社区抽出的仓库直接反哺候选集，而不是只依赖 GitHub Search
        community_items: list[Item] = hn_items + v2_items + jj_items
        counts = Counter(i.repo for i in community_items if i.repo)
        community_repos = [
            repo for repo, _ in counts.most_common(th["community_candidate_repos"])
        ]
        extra_meta, meta_health = await guard(
            "github", "repos/{owner}/{repo}",
            lambda: github.fetch_repo_meta(client, http, community_repos),
        )
        valid_community_repos = [repo for repo in community_repos if repo in extra_meta]

        search_repos = [i.repo for i in gh_items if i.repo][: th["candidate_repos"]]
        union_repos = list(dict.fromkeys(valid_community_repos + search_repos))
        meta = {i.repo: i for i in gh_items if i.repo}
        meta.update(extra_meta)

        growth, growth_health = await guard(
            "github", "repos/{owner}/{repo}/stargazers/history",
            lambda: github.fetch_growth(
                client, http, union_repos,
                window_days=days,
                limit=len(union_repos),
                meta=meta,
                anomaly_daily_share=th["anomaly_daily_share"],
                anomaly_min_age_days=th["anomaly_min_repo_age_days"],
                low_fork_star_ratio=th["low_fork_star_ratio"],
            ),
        )
        op_items, op_health_raw = await operators.fetch_all(op_client, op_sources, http)
        op_health = [SourceHealth.model_validate(h) for h in op_health_raw]

        if growth_health.ok:
            gh_health.items = len(gh_items) + len(growth)
    finally:
        if owned_client:
            await client.aclose()
            if op_client is not client:
                await op_client.aclose()

    items = gh_items + community_items
    health_list = [gh_health, meta_health, hn_health, v2_health, jj_health]
    reports_dir = out_dir or (ROOT / "data" / "reports")
    append_snapshot(
        reports_dir.parent / "snapshots",
        run_at=now,
        items=items,
        growth=growth,
        health=health_list,
        operator_items=op_items,
        operator_health=op_health,
    )
    clusters, unmatched = build_clusters(items, growth)
    ranked = rank(clusters, keyword_topics(unmatched), top_n)
    ranked.operator_items = op_items
    ranked.operator_health = op_health
    leads = await generate_leads(ranked, llm, client=client) if llm else {}
    md_path, json_path = save_report(
        ranked, health_list, reports_dir, run_at=now, days=days, top_n=top_n, leads=leads
    )
    return md_path, json_path, health_list


def report_from_probe(*, top_n: int = 10, days: int = 30, out_dir: Path | None = None) -> tuple[Path, Path]:
    """离线回放：用 Day 0 录制的真实数据重建日报，不消耗 API 配额。"""
    from radar.output.samples import load_latest_probe

    probe = load_latest_probe()
    if probe is None:
        raise FileNotFoundError("未找到 data/probe/probe-*.json，请先运行 probe")
    clusters, unmatched = build_clusters(probe.items, probe.growth)
    ranked = rank(clusters, keyword_topics(unmatched), top_n)
    return save_report(
        ranked,
        probe.health,
        out_dir or (ROOT / "data" / "reports"),
        run_at=probe.run_at,
        days=days,
        top_n=top_n,
    )


def run_once(**kwargs) -> tuple[Path, Path, list[SourceHealth]]:
    return asyncio.run(run_pipeline(**kwargs))
