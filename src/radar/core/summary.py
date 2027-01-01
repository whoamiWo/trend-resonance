"""可选 LLM 一句话导读：仅 Top N，按 cluster_id + prompt_version 缓存，失败回退模板。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import httpx

from radar.core.ranker import RankedReport, ScoredCluster

PROMPT_VERSION = "v1"


@dataclass
class LLMConfig:
    api_key: str
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o-mini"
    cache_path: Path = Path("data/llm_cache.jsonl")
    top_n: int = 10


class SummaryCache:
    def __init__(self, path: Path):
        self.path = path
        self.entries: dict[str, str] = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                    self.entries[str(row["key"])] = str(row["text"])
                except (KeyError, ValueError):
                    continue

    def get(self, key: str) -> str | None:
        return self.entries.get(key)

    def put(self, key: str, text: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"key": key, "text": text}, ensure_ascii=False) + "\n")
        self.entries[key] = text


def cluster_key(s: ScoredCluster) -> str:
    """cluster_id = repo@最新统计日；避免同一仓库隔天复用过期导读。"""
    last_day = s.cluster.growth.daily[-1][0] if (s.cluster.growth and s.cluster.growth.daily) else "nodate"
    return f"{s.cluster.repo}@{last_day}|{PROMPT_VERSION}"


def template_lead(s: ScoredCluster) -> str:
    c = s.cluster
    g = c.growth
    if g is None:
        return ""
    risk = "；需注意：" + "、".join(g.anomaly_flags) if g.anomaly_flags else "；未见明显异常围栏命中"
    return (
        f"近 30 天增星 +{g.delta_30d}（{g.stars_total} stars），"
        f"命中 {c.multi_source} 个信号源（{', '.join(c.sources)}）{risk}。"
    )


async def generate_leads(
    report: RankedReport,
    cfg: LLMConfig,
    client: httpx.AsyncClient | None = None,
) -> dict[str, str]:
    """仅对共振栏 Top N 生成导读；缓存命中不重复调用；任何异常回退模板。"""
    cache = SummaryCache(cfg.cache_path)
    leads: dict[str, str] = {}
    targets = report.resonance[: cfg.top_n] or report.github_only[: cfg.top_n]
    if not cfg.api_key:
        return {s.cluster.repo: template_lead(s) for s in targets}

    owned = client is None
    client = client or httpx.AsyncClient(timeout=15.0)
    try:
        for s in targets:
            key = cluster_key(s)
            cached = cache.get(key)
            if cached is not None:
                leads[s.cluster.repo] = cached
                continue
            fallback = template_lead(s)
            prompt = (
                "你是中文技术编辑。请用一句不超过 60 字的中文客观导读，"
                "只依据下列可核验数据，不猜测项目用途、不夸大、不编造事实：\n"
                f"仓库：{s.cluster.repo}\n近30天增星：{s.cluster.growth.delta_30d if s.cluster.growth else 0}\n"
                f"总星数：{s.cluster.growth.stars_total if s.cluster.growth else 0}\n"
                f"命中源：{', '.join(s.cluster.sources)}\n"
                f"异常标注：{';'.join(s.cluster.growth.anomaly_flags) if s.cluster.growth and s.cluster.growth.anomaly_flags else '无'}\n"
            )
            try:
                resp = await client.post(
                    f"{cfg.base_url.rstrip('/')}/chat/completions",
                    headers={"Authorization": f"Bearer {cfg.api_key}"},
                    json={
                        "model": cfg.model,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.2,
                        "max_tokens": 120,
                    },
                )
                resp.raise_for_status()
                text = resp.json()["choices"][0]["message"]["content"].strip()
                leads[s.cluster.repo] = text or fallback
                cache.put(key, leads[s.cluster.repo])
            except Exception:  # noqa: BLE001 - LLM 为可选增强，不得影响日报生成
                leads[s.cluster.repo] = fallback
    finally:
        if owned:
            await client.aclose()
    return leads
