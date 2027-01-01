from datetime import UTC, datetime

from radar.core.models import Item, RepoGrowth, SourceHealth
from radar.core.ranker import rank
from radar.core.resonance import build_clusters, keyword_topics
from radar.output.report import render_markdown


def _items_and_growth():
    items = [
        Item(source="github", external_id="a/b", title="a/b", url="https://github.com/a/b",
             interaction=100, metrics={"stars": 100, "forks": 5}, repo="a/b"),
        Item(source="v2ex", external_id="1", title="推荐 a/b 这个开源项目",
             url="https://www.v2ex.com/t/1", interaction=12, repo="a/b"),
        Item(source="github", external_id="c/d", title="c/d", url="https://github.com/c/d",
             interaction=50, metrics={"stars": 50, "forks": 1}, repo="c/d"),
        Item(source="v2ex", external_id="2", title="国产 AI 编辑器讨论",
             url="https://www.v2ex.com/t/2", interaction=30),
        Item(source="juejin", external_id="3", title="国产 AI 编辑器评测",
             url="https://juejin.cn/post/3", interaction=20),
    ]
    growth = [
        RepoGrowth(repo="a/b", stars_total=100, delta_30d=500, daily=[("2026-12-31", 500)], forks=5),
        RepoGrowth(repo="c/d", stars_total=50, delta_30d=100, daily=[("2026-12-31", 100)], forks=1,
                   anomaly_flags=["低 fork 比（1/50 = 2.00%）"]),
    ]
    return items, growth


def test_community_repo_reaches_resonance():
    items, growth = _items_and_growth()
    clusters, unmatched = build_clusters(items, growth)
    assert len([c for c in clusters if c.multi_source >= 2]) == 1
    assert len(unmatched) == 2
    report = rank(clusters, keyword_topics(unmatched), top_n=5)
    assert [s.cluster.repo for s in report.resonance] == ["a/b"]
    # 无社区讨论的围栏条目留在 GitHub 独立增速榜并带 ⚠ 标注，不占「有讨论价值」的异常区
    assert [s.cluster.repo for s in report.github_only] == ["c/d"]
    assert report.anomaly == []
    # 四栏互斥：同一仓库不重复出现
    all_repos = [s.cluster.repo for s in report.resonance + report.anomaly + report.github_only]
    assert len(all_repos) == len(set(all_repos))

    discussed_anomaly = Item(
        source="v2ex", external_id="9", title="聊聊 c/d 的 star", url="https://www.v2ex.com/t/9",
        interaction=8, repo="c/d",
    )
    clusters2, _ = build_clusters(items + [discussed_anomaly], growth)
    report2 = rank(clusters2, [], top_n=5)
    # 多源命中优先进入共振栏，异常作为标注随行，不重复占异常区
    c_d = next(s for s in report2.resonance if s.cluster.repo == "c/d")
    assert c_d.cluster.growth is not None
    assert c_d.cluster.growth.anomaly_flags


def test_keyword_topics_groups_unmatched():
    items, _ = _items_and_growth()
    unmatched = [i for i in items if not i.repo]
    topics = keyword_topics(unmatched, top_n=3)
    assert any("AI" in t.keyword or "国产" in t.keyword for t in topics)
    # 全量覆盖且每条只出现一次
    all_items = [i.url for t in topics for i in t.items]
    assert sorted(all_items) == sorted(i.url for i in unmatched)
    assert sum(t.count for t in topics) == len(unmatched)


def test_report_contains_evidence_and_health():
    items, growth = _items_and_growth()
    clusters, unmatched = build_clusters(items, growth)
    report = rank(clusters, keyword_topics(unmatched), top_n=5)
    md = render_markdown(
        report,
        [SourceHealth(source="github", ok=True, items=2), SourceHealth(source="v2ex", ok=False, error="timeout")],
        run_at=datetime(2027, 1, 1, tzinfo=UTC), days=30, top_n=5,
    )
    assert "[a/b](https://github.com/a/b)" in md
    assert "https://www.v2ex.com/t/1" in md
    assert "https://www.v2ex.com/t/2" in md  # 中文社区热议条目全量带链接
    assert "https://juejin.cn/post/3" in md
    assert "FAIL" in md and "timeout" in md
    assert "共振 Top" in md and "异常 / 降权标注区" in md
