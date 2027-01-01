from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

SourceName = Literal["github", "hackernews", "v2ex", "juejin"]


class Item(BaseModel):
    source: SourceName
    external_id: str
    title: str
    url: str
    published_at: datetime | None = None
    interaction: int = 0
    metrics: dict[str, int] = Field(default_factory=dict)
    repo: str | None = None
    snippet: str = ""


class RepoGrowth(BaseModel):
    repo: str
    stars_total: int
    delta_30d: int
    daily: list[tuple[str, int]] = Field(default_factory=list)
    description: str = ""
    created_at: str = ""
    forks: int = 0
    anomaly_flags: list[str] = Field(default_factory=list)


class SourceHealth(BaseModel):
    source: SourceName
    ok: bool
    items: int = 0
    endpoint: str = ""
    error: str = ""
    elapsed_s: float = 0.0


class ProbeResult(BaseModel):
    run_at: datetime
    items: list[Item] = Field(default_factory=list)
    growth: list[RepoGrowth] = Field(default_factory=list)
    health: list[SourceHealth] = Field(default_factory=list)
    extraction_hits: int = 0
    extraction_misses: list[dict] = Field(default_factory=list)
    negative_samples: list[dict] = Field(default_factory=list)
    clusters: list[dict] = Field(default_factory=list)
