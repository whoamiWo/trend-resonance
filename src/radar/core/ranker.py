"""可审计分层排序：多源命中优先，其次 30 天增速分位与社区互动分位。"""

from __future__ import annotations

from dataclasses import dataclass, field

from radar.core.models import OperatorItem, SourceHealth
from radar.core.resonance import Cluster, TopicBucket


@dataclass
class ScoredCluster:
    cluster: Cluster
    growth_percentile: float = 0.0
    community_percentile: float = 0.0
    score: float = 0.0
    section: str = ""


@dataclass
class RankedReport:
    resonance: list[ScoredCluster] = field(default_factory=list)
    github_only: list[ScoredCluster] = field(default_factory=list)
    anomaly: list[ScoredCluster] = field(default_factory=list)
    topics: list[TopicBucket] = field(default_factory=list)
    # 运营商动态独立分栏：不参与共振排序，仅作趋势背景
    operator_items: list[OperatorItem] = field(default_factory=list)
    operator_health: list[SourceHealth] = field(default_factory=list)


def percentile(values: list[float]) -> dict[int, float]:
    """基于参考分布的秩百分位（0–100），同值取同名次。"""
    order = sorted(range(len(values)), key=lambda i: values[i])
    out = [0.0] * len(values)
    n = max(len(values) - 1, 1)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        pct = round((i + j) / 2 / n * 100, 1)
        for k in range(i, j + 1):
            out[order[k]] = pct
        i = j + 1
    return dict(enumerate(out))


def rank(clusters: list[Cluster], topics: list[TopicBucket], top_n: int) -> RankedReport:
    with_growth = [c for c in clusters if c.growth is not None]
    growth_pcts = _growth_percentile_by_repo(with_growth)
    c_pct_all = percentile([float(c.community_interaction) for c in clusters])

    scored: list[ScoredCluster] = []
    for idx, c in enumerate(clusters):
        gp = growth_pcts.get(c.repo, 0.0) if c.growth is not None else 0.0
        cp = c_pct_all.get(idx, 0.0)
        multi_norm = (c.multi_source - 1) / 3
        score = round(0.40 * min(multi_norm, 1.0) + 0.35 * gp / 100 + 0.25 * cp / 100, 4)
        scored.append(ScoredCluster(cluster=c, growth_percentile=gp, community_percentile=cp, score=score))

    # 排序键明确体现「分层器」语义：先多源命中，再增速分位，再互动分位
    scored.sort(
        key=lambda s: (
            s.cluster.multi_source >= 2 and s.cluster.growth is not None,
            s.cluster.multi_source,
            s.growth_percentile,
            s.community_percentile,
            s.score,
        ),
        reverse=True,
    )

    report = RankedReport(topics=topics)
    for s in scored:
        c = s.cluster
        if c.growth is None:
            continue
        is_resonance = c.multi_source >= 2
        is_anomaly = bool(c.growth.anomaly_flags) and (c.multi_source >= 2 or c.community_interaction > 0)
        if is_resonance and len(report.resonance) < top_n:
            s.section = "resonance"
            report.resonance.append(s)
        elif is_anomaly and len(report.anomaly) < top_n:
            s.section = "anomaly"
            report.anomaly.append(s)
        elif not is_resonance and len(report.github_only) < top_n:
            s.section = "github_only"
            report.github_only.append(s)
    return report


def _growth_percentile_by_repo(with_growth: list[Cluster]) -> dict[str, float]:
    pct = percentile([float(c.growth.delta_30d) for c in with_growth if c.growth])  # type: ignore[union-attr]
    return {c.repo: pct.get(idx, 0.0) for idx, c in enumerate(with_growth)}
