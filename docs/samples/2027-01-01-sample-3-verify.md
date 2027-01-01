# 中文开源日报 · 样板 3：查证卡

日期：2027-01-01（UTC 采集，北京时间口径） · 样板版 / 非自动发布

> 假设场景：群里有人甩来一个热门仓库，3 分钟内给出是否值得试用的可复核依据。

### stablyai/orca

**判断**：查证结论：30 天增星 +77058，fork/star=6.55%，信号一致，可试用。

- 30 天真实增星：**+77058**（当前 228714 stars / 14974 forks）
- 日增星曲线（近 30 天）：`▅▆█▇▇█▆▅▇█▇▇▇▅▆▇▇▇▇▇▅▅▆▇▇▇▅▁`
- 风险标注：未见明显异常围栏命中
- 证据：[GitHub 仓库](https://github.com/stablyai/orca) · [Star 历史 API](https://api.github.com/repos/stablyai/orca/stargazers/history)

### morluto/rea

**判断**：查证结论：30 天增星 +32700，fork/star=23.61%，信号一致，可试用。

- 30 天真实增星：**+32700**（当前 518606 stars / 122443 forks）
- 日增星曲线（近 30 天）：`▅▆▆▆▆▆▅▅▆▆▆▆▆▅▅▅▆▆▆▅▅▅▆██▇▅▁`
- 风险标注：未见明显异常围栏命中
- 证据：[GitHub 仓库](https://github.com/morluto/rea) · [Star 历史 API](https://api.github.com/repos/morluto/rea/stargazers/history)

### mattpocock/skills

**判断**：查证结论：30 天增星 +26789，fork/star=8.46%，信号一致，可试用。

- 30 天真实增星：**+26789**（当前 363856 stars / 30774 forks）
- 日增星曲线（近 30 天）：`▅▄▅▅▄▄▄▄▄▅▆▇▆▆▅▅▅▅▅▄▃▄▄▅██▆▁`
- 风险标注：未见明显异常围栏命中
- 证据：[GitHub 仓库](https://github.com/mattpocock/skills) · [Star 历史 API](https://api.github.com/repos/mattpocock/skills/stargazers/history)

## 负例样本（为什么不能只看标题和 star）

- hackernews · [The $25B Eigenvector (2006) [pdf]](https://www.rose-hulman.edu/~bryan/googleFinalVersionFixed.pdf) → 误抽候选 `bryan/googleFinalVersionFixed.pdf`
- v2ex · [pancake waffo 大陆个人还能申请吗？](https://www.v2ex.com/t/1269136) → 误抽候选 `Country/region`
- v2ex · [什么值得看（smzdk）更新了：150+外媒早晚报、跨天事件时间线，顺便开了免费 RSS/TG [送码]](https://www.v2ex.com/t/1268921) → 误抽候选 `RSS/TG`
- v2ex · [[送终身 License] 支持语音输入和实时字幕的 Mac 翻译工作台，主要不想用沉浸式翻译了](https://www.v2ex.com/t/1268781) → 误抽候选 `AI/JS`
- v2ex · [做了个美国题材的每日冷门答题小游戏 Amerillion（类 Krillion/Eurillion）](https://www.v2ex.com/t/1269131) → 误抽候选 `Krillion/Eurillion`

## 数据健康度

- github: OK · 30 条 · 3.34s
- hackernews: OK · 100 条 · 2.45s
- v2ex: OK · 100 条 · 1.37s
- juejin: OK · 50 条 · 0.45s

## 传播验证问题

你会把这份日报转发到自己的技术群吗？如果不会，是哪一条让你觉得不值得？
