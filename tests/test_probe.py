from radar.core.models import Item, ProbeResult, RepoGrowth, SourceHealth
from radar.output.samples import build_samples, sparkline
from radar.probe import render_health


def _sample_result():
    return ProbeResult(
        run_at="2027-01-01T00:00:00Z",
        items=[
            Item(source="github", external_id="astral-sh/uv", title="astral-sh/uv",
                 url="https://github.com/astral-sh/uv", interaction=50000,
                 metrics={"stars": 50000, "forks": 900}, repo="astral-sh/uv"),
            Item(source="hackernews", external_id="1", title="uv is fast",
                 url="https://github.com/astral-sh/uv", interaction=120,
                 metrics={"points": 100, "comments": 10}, repo="astral-sh/uv"),
        ],
        growth=[RepoGrowth(repo="astral-sh/uv", stars_total=50000, delta_30d=1200,
                           daily=[("2026-12-28", 30), ("2026-12-29", 50)], forks=900)],
        health=[SourceHealth(source="github", ok=True, items=1),
                SourceHealth(source="hackernews", ok=True, items=1),
                SourceHealth(source="v2ex", ok=False, error="timeout"),
                SourceHealth(source="juejin", ok=True, items=0)],
        extraction_hits=1,
        clusters=[{"repo": "astral-sh/uv", "sources": ["github", "hackernews"], "multi_source": 2}],
    )


def test_sparkline():
    assert sparkline([("d1", 0), ("d2", 10)]) == "▁█"


def test_render_health_reports_failure_and_multi_source():
    text = render_health(_sample_result())
    assert "FAIL" in text and "timeout" in text
    assert "多源共振簇数：1" in text


def test_build_samples_outputs_three_files(tmp_path):
    paths = build_samples(_sample_result(), out_dir=tmp_path)
    assert len(paths) == 3
    for p in paths:
        body = p.read_text(encoding="utf-8")
        assert "astral-sh/uv" in body
        assert "数据健康度" in body
