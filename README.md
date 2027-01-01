# Trend Resonance Radar

面向中文开发者的「带证据链的中文开源日报」。每日自动产出：GitHub 真实增速 × 多社区共振排序，所有结论可点回逐日 Star 历史、原帖与运营商官方原文链接。

- **在线阅读**：https://whoamiwo.github.io/trend-resonance/ （首页含最新一期 + 按年月归档，支持 [RSS 订阅](https://whoamiwo.github.io/trend-resonance/feed.xml)）
- **为什么可信**：纯规则引擎、零 LLM 依赖（导读可选 LLM），多源共振才上榜；异常增速只标注不静默过滤；发现错误结论可提 Issue，下一期会公开标注修正。
- **样板日报**：`docs/samples/` 三份（头版判断 / 共振榜 / 复核向）。

当前状态：**Day 0 探针 + 核心管线已跑通**，含「运营商动态」独立分栏（移动/联通/电信/广电官方 + C114 + NTT/Verizon，共 7 源）。

访谈提纲见 `docs/interview-guide.md`。

## 当前状态（2027-01-01 实测）

| 源 | 状态 | 实测结论 |
|---|---|---|
| GitHub Search + `stargazers/history` | 可用 | 单仓一次调用回溯约 210 天逐日增星，零冷启动；Search 认证 30 req/min |
| HN Algolia | 可用 | `search_by_date` 返回标题/URL/points/comments，最稳的英文信号 |
| V2EX | 镜像可用 | `www.v2ex.com` 超时；`global.v2ex.co/feed/tab/{tech,creative}.xml` 可用（Atom，不含回复数） |
| 掘金 | 官方接口可用 | `rsshub.app` 超时；`content_api/v1/content/article_rank` 可用且含 view/like/collect/comment |
| 运营商官方（移动/联通/电信/广电）+ C114 + NTT/Verizon | 可用（2027-01-01 实测） | 「运营商动态」独立分栏，不参与共振排序；移动 JSON、联通 SSR、电信香港 RSS、C114 GB2312 RSS、广电 HTML、NTT RDF、Verizon HTML，共 7 源逐源健康度上报。仅取标题+原文链接+来源+日期，不转载正文；电信香港 RSS 条款限个人非商业参考 |

## 运行

```bash
# 依赖已具备时（httpx / pydantic / PyYAML / jinja2 / defusedxml / pytest / ruff）
PYTHONPATH=src python3 -m radar run --days 30 --top 10 --no-llm   # 完整管线：四源 → 共振 → 日报 + JSON
PYTHONPATH=src python3 -m radar run --from-probe                   # 用录制探针数据离线回放，零 API 消耗
PYTHONPATH=src python3 -m radar probe       # Day 0 探针：四源实测 + 命中率 + 负例样本
PYTHONPATH=src python3 -m radar samples     # 生成 3 份「3 条判断 + 证据链」样板日报
PYTHONPATH=src python3 -m radar site        # 生成静态首页 + RSS（docs/）
pytest -q && ruff check .

# 或创建独立虚拟环境：python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
```

GitHub 未认证 core 仅 60 次/小时，建议配置 `GITHUB_TOKEN`（5000 次/小时）；配额耗尽时传输层会立即短路并在健康度里给出恢复倒计时，不会逐仓空转重试。

## 定时调度

`.github/workflows/radar.yml` 每日 UTC 00:00（北京时间 08:00）运行，先过 `ruff` + `pytest` 门禁，再出报、写按日 JSONL 快照（`data/snapshots/`）、生成静态首页与 RSS（`docs/`，含 `reports/` 归档）并自动回提交。失败时自动写「今日停更 + 原因」公告，不输出残缺日报。可选配置仓库 secret `RADAR_GITHUB_TOKEN`（PAT，5000 次/小时）；不配置时回退到 Actions 内置 `GITHUB_TOKEN`（1000 次/小时/仓），本项目的调用量在预算内。

## 可选 LLM 导读

默认纯规则、零外部依赖。设置 `LLM_API_KEY`（OpenAI 兼容接口，含 Ollama；可用 `LLM_BASE_URL` / `LLM_MODEL` 覆盖）后加 `--llm`，仅对 Top 10 生成一句话导读，按 `cluster_id + prompt_version` 缓存在 `data/llm_cache.jsonl`；无 Key 或调用失败时自动回退为纯数据模板导读，不影响出报。

## 推广

`docs/interview-guide.md`（10 人访谈与决策门槛）、`docs/samples/`（3 份样板日报）、`docs/launch-draft.md`（Linux.do / V2EX 首发文案模板与合规清单）。

## 决策门槛

先完成 10 个开发者访谈（见 `docs/interview-guide.md`）。若 ≥6 人主要靠 AI / 社群推荐发现项目，且「查证工具」需求强于「日更榜单」，则先做「一键证据卡 / 查证工具」，日报作为副产品。
