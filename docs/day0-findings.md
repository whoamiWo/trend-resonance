# Day 0 探针实测结论（2027-01-01）

原始数据：`data/probe/probe-2027-01-01.json`，健康度：`data/probe/health.md`，样板日报：`docs/samples/2027-01-01-sample-{1,2,3}-*.md`。

## 四源可用性

| 源 | 状态 | 条目 | 关键发现 |
|---|---|---|---|
| GitHub Search + `stargazers/history` | OK | 30 仓 + 30 条 30 天日增星 | 零冷启动成立；`sort:stars` 偏向老牌大仓，Day 1 需按增量/创建时间切片 |
| HN Algolia | OK | 100 | 稳定 |
| V2EX | OK | 100 | `www.v2ex.com` 超时；`global.v2ex.co` 镜像可用，Atom 不含回复数 |
| 掘金 | OK | 50 | `rsshub.app` 超时；官方 `content/article_rank` 可用且含 view/like/collect/comment，**建议正式放弃 RSSHub 依赖** |

## 核心发现：共振为 0 的真实原因不是抽取率，而是候选集不重叠

- 社区条目 250 条（HN 100 / V2EX 100 / 掘金 50），抽出 `owner/repo` 18 条（7.2%）。
- 分源命中：V2EX **15/100**、HN **3/100**、掘金 **0/50**。
- 但**多源共振簇 = 0**：社区抽出的 18 个仓库与 GitHub Search 按 stars 取回的 Top 30 候选集**完全不重叠**。
- 因此 v2.0 的「GitHub 增速榜 ∩ 中文社区」在主榜口径下当天为空；样板 2 已如实输出「今日共振为空」+ 趋势背景，未造结论。

**Day 1 修正方案**：不再只用 GitHub Search 定义候选集，而是把社区抽出的 `owner/repo` 直接加入候选集，用 `/repos/{owner}/{repo}` + `/stargazers/history` 补全元信息与真实日增星（每仓 2 次 core 调用，30 仓约 60 次，在认证 5000/h 预算内）。这样「社区讨论 + 真实增长」才能在同一集合里求交集。

## 抗噪与负例

- 已回收 5 类负例（`Country/region`、`RSS/TG`、`AI/JS`、`Krillion/Eurillion`、`bryan/googleFinalVersionFixed.pdf`），见 `data/probe/probe-2027-01-01.json` 的 `negative_samples`。
- 正例中发现 1 个误命中 `yaml/json`（V2EX 文本里的路径-like 串），Day 1 应加入 owner/repo 校验负例集，并要求候选仓库在 GitHub `/repos` 实际存在后才纳入共振。

## 对启动决策的影响

Day 0 的 10 个用户访谈尚未进行（需由你本人联系受访者，访谈提纲在 `docs/interview-guide.md`）。技术侧结论已明确：**四源可稳定采集，但「共振」必须靠社区反哺候选集，否则主栏目长期空栏**。样板日报 3 份可直接用于传播验证：发给 3–5 位开发者，只问「你会转发到技术群吗？为什么？」。
