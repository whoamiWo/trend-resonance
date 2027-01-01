"""owner/repo 共振合并与无关联社区话题的关键词背景聚类。"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from radar.core.models import Item, RepoGrowth

WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_.+-]{2,}|[\u4e00-\u9fff]{2,4}")
STOPWORDS = {"the", "and", "for", "with", "from", "this", "that", "github", "开源", "项目", "分享", "推荐", "一个", "可以", "什么", "怎么", "如何", "使用", "不会", "还是", "已经", "我们", "你们", "大家", "一下", "这个", "那个"}


@dataclass
class Cluster:
    repo: str
    sources: list[str]
    items: list[Item] = field(default_factory=list)
    growth: RepoGrowth | None = None
    multi_source: int = 0
    community_interaction: int = 0


@dataclass
class TopicBucket:
    keyword: str
    count: int
    items: list[Item] = field(default_factory=list)


def build_clusters(items: list[Item], growth: list[RepoGrowth]) -> tuple[list[Cluster], list[Item]]:
    by_repo: dict[str, list[Item]] = defaultdict(list)
    for it in items:
        if it.repo:
            by_repo[it.repo.lower()].append(it)
    growth_map = {g.repo.lower(): g for g in growth}
    clusters: list[Cluster] = []
    for repo, its in by_repo.items():
        g = growth_map.get(repo)
        source_set = {i.source for i in its}
        if g is not None:
            # GitHub 真实增速本身算一个信号源：增长 + 任一社区命中即构成共振
            source_set.add("github")
        srcs = sorted(source_set)
        if g is None and len(srcs) < 2:
            continue  # 既不增长也无跨源命中，不进榜
        community_interaction = sum(i.interaction for i in its if i.source != "github")
        clusters.append(
            Cluster(
                repo=repo,
                sources=srcs,
                items=its,
                growth=g,
                multi_source=len(srcs),
                community_interaction=community_interaction,
            )
        )
    unmatched = [i for i in items if i.source in ("v2ex", "juejin") and not i.repo]
    return clusters, unmatched


def keyword_topics(unmatched: list[Item], top_n: int = 5) -> list[TopicBucket]:
    """中文社区无仓库关联条目按关键词分组，全量覆盖且每条只出现一次。"""
    counter: Counter[str] = Counter()
    words_by_item: dict[int, set[str]] = {}
    for idx, it in enumerate(unmatched):
        words = {w.lower() for w in WORD_RE.findall(it.title) if w.lower() not in STOPWORDS}
        words_by_item[idx] = words
        for w in words:
            counter[w] += 1
    top_keywords = [k for k, c in counter.most_common(top_n) if c >= 2]
    grouped: dict[str, list[Item]] = {k: [] for k in top_keywords}
    grouped["其他话题"] = []
    for idx, it in enumerate(unmatched):
        bucket = next((k for k in top_keywords if k in words_by_item[idx]), "其他话题")
        grouped[bucket].append(it)
    # 分配后不足 2 条的关键词并入「其他话题」，避免零碎小标题
    other: list[Item] = list(grouped["其他话题"])
    result: list[TopicBucket] = []
    for k, v in grouped.items():
        if k == "其他话题":
            continue
        if len(v) < 2:
            other.extend(v)
        else:
            result.append(TopicBucket(keyword=k, count=len(v), items=v))
    if other:
        result.append(TopicBucket(keyword="其他话题", count=len(other), items=other))
    return result
