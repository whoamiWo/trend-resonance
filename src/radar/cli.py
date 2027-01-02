"""CLI 入口：完整日报、Day 0 探针与样板日报。"""

from __future__ import annotations

import argparse
import asyncio
import os

from radar.core.summary import LLMConfig
from radar.output.samples import build_samples, load_latest_probe
from radar.output.site import build_site
from radar.pipeline import report_from_probe, run_once
from radar.probe import ROOT, load_config, render_health, run_probe, save_probe
from radar.sources import operators
from radar.sources.base import SourceConfig


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="radar", description="带证据链的中文开源日报")
    parser.add_argument("command", choices=["run", "probe", "samples", "site", "operators"])
    parser.add_argument("--repo-slug", default="", help="GitHub Pages 域名前缀，用于 RSS 绝对链接")
    parser.add_argument("--token", default=os.getenv("GITHUB_TOKEN", ""), help="GitHub PAT（可选，提升配额）")
    parser.add_argument("--days", type=int, default=30, help="增速窗口天数")
    parser.add_argument("--top", type=int, default=10, help="各分栏上限")
    parser.add_argument("--no-llm", action="store_true", help="纯规则模式（默认）")
    parser.add_argument("--llm", action="store_true", help="启用可选 LLM 一句话导读（需 LLM_API_KEY）")
    parser.add_argument("--llm-base-url", default=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"))
    parser.add_argument("--llm-model", default=os.getenv("LLM_MODEL", "gpt-4o-mini"))
    parser.add_argument("--from-probe", action="store_true", help="用录制探针数据离线回放，不调用 API")
    args = parser.parse_args(argv)

    if args.command == "run" and args.from_probe:
        md, js = report_from_probe(top_n=args.top, days=args.days)
        print(f"离线回放日报：{md}\nJSON：{js}")
        return 0

    if args.command == "run":
        llm = None
        if args.llm and not args.no_llm:
            llm = LLMConfig(
                api_key=os.getenv("LLM_API_KEY", ""),
                base_url=args.llm_base_url,
                model=args.llm_model,
                cache_path=ROOT / "data" / "llm_cache.jsonl",
                top_n=min(10, args.top),
            )
        md, js, health = run_once(days=args.days, top_n=args.top, token=args.token, llm=llm)
        print(f"日报：{md}\nJSON：{js}")
        for h in health:
            print(f"  {h.source}: {'OK' if h.ok else 'FAIL'} · {h.items} 条" + (f" · {h.error[:80]}" if h.error else ""))
        return 0 if any(h.ok for h in health) else 1

    if args.command == "probe":
        result = asyncio.run(run_probe(token=args.token))
        path = save_probe(result)
        print(render_health(result))
        print(f"已保存：{path}")
        return 0 if any(h.ok for h in result.health) else 1

    if args.command == "site":
        index, rss = build_site(repo_slug=args.repo_slug)
        print(f"静态首页：{index}\nRSS：{rss}")
        return 0

    if args.command == "operators":
        async def _probe() -> tuple[list, list[dict]]:
            async with operators.make_client() as client:
                return await operators.fetch_all(client, load_config().get("operators", []), SourceConfig())

        op_items, op_health = asyncio.run(_probe())
        for h in op_health:
            print(
                f"{h['source']}: {'OK' if h['ok'] else 'FAIL'} · {h['items']} 条 · {h['elapsed_s']}s"
                + (f" · {h['error'][:100]}" if h["error"] else "")
            )
        ok_count = sum(1 for h in op_health if h["ok"])
        print(f"运营商源：{ok_count}/{len(op_health)} 可用，共 {len(op_items)} 条")
        return 0 if ok_count == len(op_health) else 1

    result = load_latest_probe()
    if result is None:
        print("未找到探针数据，先执行一次真实采集…")
        result = asyncio.run(run_probe(token=args.token))
        save_probe(result)
    for p in build_samples(result):
        print(f"已生成：{p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
