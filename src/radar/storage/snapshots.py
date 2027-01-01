"""按日 JSONL 快照归档：小、可 diff、可离线复算，不提交 SQLite 二进制。"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from radar.core.models import Item, OperatorItem, RepoGrowth, SourceHealth


def append_snapshot(
    out_dir: Path,
    *,
    run_at: datetime,
    items: list[Item],
    growth: list[RepoGrowth],
    health: list[SourceHealth],
    operator_items: list[OperatorItem] | None = None,
    operator_health: list[SourceHealth] | None = None,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    day = run_at.astimezone(UTC).date().isoformat()
    path = out_dir / f"{day}.jsonl"
    lines: list[str] = []
    for it in items:
        lines.append(json.dumps({"kind": "item", **it.model_dump(mode="json")}, ensure_ascii=False))
    for g in growth:
        lines.append(json.dumps({"kind": "growth", **g.model_dump(mode="json")}, ensure_ascii=False))
    for op in operator_items or []:
        lines.append(json.dumps({"kind": "operator_item", **op.model_dump(mode="json")}, ensure_ascii=False))
    for h in health + (operator_health or []):
        lines.append(json.dumps({"kind": "health", **h.model_dump(mode="json")}, ensure_ascii=False))
    # 同一天重跑覆盖当日文件；跨日文件只增不改，保证历史不可变且可复现
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def load_growth_snapshots(data_dir: Path, days: int = 30) -> list[RepoGrowth]:
    """读取近 N 天归档中的增速记录，供后续滚动参考分布使用。"""
    cutoff = datetime.now(UTC).date() - timedelta(days=days)
    out: list[RepoGrowth] = []
    for path in sorted((data_dir / "snapshots").glob("*.jsonl")):
        try:
            day = datetime.strptime(path.stem, "%Y-%m-%d").date()
        except ValueError:
            continue
        if day < cutoff:
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("kind") == "growth":
                out.append(RepoGrowth.model_validate({k: v for k, v in row.items() if k != "kind"}))
    return out
