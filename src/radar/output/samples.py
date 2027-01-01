"""生成 3 份样板日报，用于验证「判断 + 证据链」形态的传播力。"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from radar.core.models import Item, ProbeResult, RepoGrowth
from radar.probe import ROOT


def sparkline(daily: list[tuple[str, int]], width: int = 28) -> str:
    if not daily:
        return "(无数据)"
    vals = [v for _, v in daily[-width:]]
    peak = max(vals) or 1
    bars = " ▁▂▃▄▅▆▇█"
    return "".join(bars[1 + min(7, round(v / peak * 7))] for v in vals)


def _repo_card(g: RepoGrowth, items: list[Item], judgment: str) -> str:
    src_links = [it for it in items if it.repo == g.repo and it.source != "github"][:2]
    flags = "；".join(g.anomaly_flags) if g.anomaly_flags else "未见明显异常围栏命中"
    lines = [
        f"### [{g.repo}](https://github.com/{g.repo})",
        "",
        f"**判断**：{judgment}",
        "",
        f"- 30 天真实增星：**+{g.delta_30d}**（当前 {g.stars_total} stars / {g.forks} forks）",
        f"- 日增星曲线（近 {len(g.daily)} 天）：`{sparkline(g.daily)}`",
        f"- 风险标注：{flags}",
        f"- 证据：[GitHub 仓库](https://github.com/{g.repo}) · [Star 历史 API](https://api.github.com/repos/{g.repo}/stargazers/history)",
    ]
    for it in src_links:
        lines.append(f"- 社区原帖（{it.source}，互动 {it.interaction}）：[{it.title[:60]}]({it.url})")
    lines.append("")
    return "\n".join(lines)


def _header(title: str, result: ProbeResult, note: str) -> list[str]:
    day = datetime.now(UTC).date().isoformat()
    return [
        f"# {title}",
        "",
        f"日期：{day}（UTC 采集，北京时间口径） · 样板版 / 非自动发布",
        "",
        f"> {note}",
        "",
    ]


def _footer(result: ProbeResult) -> list[str]:
    lines = ["## 数据健康度", ""]
    for h in result.health:
        lines.append(f"- {h.source}: {'OK' if h.ok else 'FAIL'} · {h.items} 条 · {h.elapsed_s}s" + (f" · {h.error[:100]}" if h.error else ""))
    lines += [
        "",
        "## 传播验证问题",
        "",
        "你会把这份日报转发到自己的技术群吗？如果不会，是哪一条让你觉得不值得？",
        "",
    ]
    return lines


def build_samples(result: ProbeResult, out_dir: Path | None = None) -> list[Path]:
    out = out_dir or (ROOT / "docs" / "samples")
    out.mkdir(parents=True, exist_ok=True)
    day = datetime.now(UTC).date().isoformat()
    growth = [g for g in result.growth if g.delta_30d > 0]
    items = result.items
    paths: list[Path] = []

    # 样板 1：主榜「3 条判断 + 证据链」
    s1 = _header("中文开源日报 · 样板 1：主榜", result, "头版只给 3 条判断，每条带真实 30 天日增星、原帖链接与风险标注；榜单退居附录。")
    for g in growth[:3]:
        label = "真实高增星" if not g.anomaly_flags else "高增星但需谨慎"
        s1.append(_repo_card(g, items, f"过去 30 天{label}，值得花 20 分钟看它的解决方式。"))
    s1 += ["## 附录：30 天增星 Top 10", ""]
    for i, g in enumerate(growth[:10], 1):
        s1.append(f"{i}. `{g.repo}` +{g.delta_30d} · {g.stars_total} stars" + (f" · ⚠ {';'.join(g.anomaly_flags)}" if g.anomaly_flags else ""))
    s1 += [""] + _footer(result)
    p1 = out / f"{day}-sample-1-main.md"
    p1.write_text("\n".join(s1), encoding="utf-8")
    paths.append(p1)

    # 样板 2：多源共振（若共振为 0，诚实呈现并给趋势背景）
    s2 = _header("中文开源日报 · 样板 2：社区共振", result, "回答「哪些项目真在涨，同时正在被中英文社区讨论」。共振为 0 时如实标注，不造结论。")
    multi = [c for c in result.clusters if c["multi_source"] >= 2]
    if multi:
        for c in multi[:3]:
            g = next((x for x in growth if x.repo == c["repo"]), None)
            if g:
                s2.append(_repo_card(g, items, f"多源×{c['multi_source']} 共振：{', '.join(c['sources'])} 同时命中，可作为本周重点观察对象。"))
    else:
        s2 += [
            "**今日共振为空**（社区条目中可核验的 owner/repo 命中率极低），因此不输出「共振 Top 10」。",
            "",
            "以下为「趋势背景」：中文社区热议但尚未对应到具体仓库的话题。",
            "",
        ]
        cn = [i for i in items if i.source in ("v2ex", "juejin")][:5]
        for it in cn:
            s2.append(f"- [{it.title[:70]}]({it.url})（{it.source}，互动 {it.interaction}）")
        s2.append("")
    s2 += _footer(result)
    p2 = out / f"{day}-sample-2-resonance.md"
    p2.write_text("\n".join(s2), encoding="utf-8")
    paths.append(p2)

    # 样板 3：查证卡（验证「被推荐后查证」这一潜在 pivot）
    s3 = _header("中文开源日报 · 样板 3：查证卡", result, "假设场景：群里有人甩来一个热门仓库，3 分钟内给出是否值得试用的可复核依据。")
    picks = growth[:3] if growth else []
    for g in picks:
        ratio = f"{g.forks / g.stars_total:.2%}" if g.stars_total else "n/a"
        s3.append(_repo_card(g, items, f"查证结论：30 天增星 +{g.delta_30d}，fork/star={ratio}，{'建议先验证真实用途' if g.anomaly_flags else '信号一致，可试用'}。"))
    s3 += ["## 负例样本（为什么不能只看标题和 star）", ""]
    for neg in result.negative_samples[:5]:
        s3.append(f"- {neg['source']} · [{neg['title'][:60]}]({neg['url']}) → 误抽候选 `{', '.join(neg['candidates'][:3])}`")
    s3 += [""] + _footer(result)
    p3 = out / f"{day}-sample-3-verify.md"
    p3.write_text("\n".join(s3), encoding="utf-8")
    paths.append(p3)
    return paths


def load_latest_probe() -> ProbeResult | None:
    d = ROOT / "data" / "probe"
    files = sorted(d.glob("probe-*.json"))
    if not files:
        return None
    return ProbeResult.model_validate_json(files[-1].read_text(encoding="utf-8"))
