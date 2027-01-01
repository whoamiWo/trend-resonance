# Day 0 探针健康度报告

采集时间（UTC）：2027-01-01T07:25:13.481583+00:00

## 四源实测

| 源 | 状态 | 条目 | 耗时(s) | 端点/错误 |
|---|---|---|---|---|
| github | OK | 30 | 3.34 | search/repositories |
| hackernews | OK | 100 | 2.45 | search_by_date |
| v2ex | OK | 100 | 1.37 | https://global.v2ex.co/feed/tab/tech.xml,https://global.v2ex.co/feed/tab/creative.xml |
| juejin | OK | 50 | 0.45 | https://api.juejin.cn/content_api/v1/content/article_rank |

## 共振命中率（核心风险指标）

- 社区条目总数：250（HN / V2EX / 掘金）
- 成功抽取 owner/repo：18（7.2%）
- 负例候选样本：5
- 多源共振簇数：0
- GitHub 30 天增星 Top 5：stablyai/orca(+77058)、morluto/rea(+32700)、mattpocock/skills(+26789)、dietrichgebert/ponytail(+20302)、affaan-m/ecc(+18519)

## 判定

中文社区 owner/repo 共振稀疏：启用主题关键词补充键，避免「共振 Top 10」空栏。
