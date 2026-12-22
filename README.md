# Market Pulse 美股情绪 APP

首页使用 [V2 回撤与恐慌修复策略](docs/dip-v2.md)，实行 0–100 分加必要条件。原五项分仅供对照。实盘记录、历史事件回测与同期分批投入比较分开展示，不联动 ETF 溢价。

公开访问地址：<https://uui000718-ai.github.io/us-market-sentiment-app/>

项目每天通过 GitHub Actions 抓取 AAII、纳斯达克100预估市盈率、NAAIM、VIX、QQQ RSI 和 CFTC 机构仓位，生成 `site/data/latest.json` 并发布到 GitHub Pages。NAAIM 官方公开表为延迟数据，保留调查日期；超过 7 天不参与评分。

页面另设“纳指定投评分”模块，直接读取 btcdca.me 的顶部评分和12维度接口并保存为 `site/data/nasdaq-dca.json`。该模块独立展示，不参与原有五项决策权重。

“消息面与利率预期”由同一更新任务生成 `site/data/macro-brief.json`：最多三条美联储和 BEA 发布，另显示下次议息日、纽约联储公布的目标区间和联邦基金期货隐含变动。后者是市场定价估算，不是 CME FedWatch 的概率，也不参与评分。上游数据不足时不推测数值。

## 自动更新时间

- 工作日北京时间约 06:47
- 工作日北京时间约 08:17（备用更新）
- 也可以在 Actions 页面手动运行

GitHub 定时任务可能延迟数分钟。网页每次打开和点击刷新按钮时都会重新读取最新数据。

## 手机安装

- iPhone：使用 Safari 打开，点击分享按钮，选择“添加到主屏幕”
- Android：使用 Chrome 打开，在菜单中选择“安装应用”

> 指标与规则信号仅供信息参考，不构成投资建议。
