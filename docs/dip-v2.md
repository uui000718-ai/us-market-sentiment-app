# Market Pulse · 回撤与恐慌修复 V2

V2 是一套 QQQ 加仓事件筛选规则，不给仓位、止损或卖出指令，不是收益预测。评分来自 dip_strategy.py 的 evaluate；日报和历史事件逐日调用同一个函数。旧版五项分移入 legacy_decision，保留原来权重和有效期供对照。无可靠历史发布时点的 AAII、估值、NAAIM、持仓和广度不用于回填；场内 ETF 溢价、第三方评分与本规则独立。

## 信号及分值

- QQQ 复权收盘相对最近 252 个交易日（含当日）最高收盘的回撤 ≥5% / 10% / 20%：10 / 20 / 25 分。
- 近 3 日最低 Wilder RSI6 <30 / ≤20：15 / 25 分。
- VIX 近 3 日最高收盘 ≥30 / 35：20 / 25 分。否则，近 3 日有一天比其 10 日均线（含当天）高 ≥15%，或连续 3 日各自偏高 ≥5% 的区间在近 3 日结束：15 分。每项只取最高档。
- QQQ 收盘不低于 200 日均线：10 分。收涨：5 分；VIX 较近 3 日收盘峰值回落 ≥3 点：10 分。
- 触发必须同时有回撤、超卖和恐慌分，总分 ≥60。QQQ 低于 MA200 时，收涨及恐慌回落两项必须同时满足。即使 80 分以上也不自动提高仓位。价格变动率按小数 5 位判断收涨，RSI6、回撤百分数、VIX 按两位小数判档。收盘日不一致或 VIX 窗口不完整时暂停，不能靠重新分权触发。

## 借鉴与差别

[Connors 的 VIX 偏离规则](https://tradingmarkets.com/recent/trading_the_vix_short_term_strategies_for_high_probability_traders-680225)针对 SPY；[短 RSI 与长期趋势](https://chartschool.stockcharts.com/table-of-contents/trading-strategies-and-models/trading-strategies/rsi-2)使用 RSI2。这里保留既有 RSI6，按 QQQ 次日开盘评估。[McMillan 的波动峰值回落](https://www.optionstrategist.com/node/13476)涉及盘中高点，本站刻意只用收盘。[Goepfert 的纳指内部修复研究](https://sentimentrader.com/blog/the-nasdaqs-internal-momentum-is-trying-to-recover)使用广度动量，本项目仅借鉴不在初次超卖时盲目触发的想法。本站的阈值组合和权重是研究假设，不是这些作者发布的策略或战绩。

## 数据、统计与局限

- 运行 python app.py 后运行 python research.py，工作流设置 DATA_DIR=site/data 和 BUY_SIGNAL_HISTORY_PATH=data/buy-signal-history.json。研究数据写入 site/data/research.json。测试：python -m unittest discover -s tests。
- QQQ 与纳指100价格来自 Yahoo Finance。历史 VIX、VXN、VIX3M 优先 Cboe，缺当日时尝试 Yahoo。VXN 分位用 756 次收盘；广度基于当期 Slickcharts 名单与完整同期交易日，逐窗口覆盖至少 90%，只作当期风险观察。HV20 用 20 日对数收益率样本标准差乘 √252。风险等级是并行观察规则，无概率含义。
- 复权开盘 = 开盘价 × 复权收盘 / 收盘。模拟在首次满足条件后下一交易日开盘进入，第 5、20、60 或 120 个交易日收盘退出；各持有期独立去重，不纳入未满期，分组在去重后划分。比较组在同一窗口从入场起每 5 个交易日开盘投入等额资金，共用相同本金、同一终点，闲置利息为零。是事件收益比较，并非持续投资组合年化或策略相对全年定投的超额。暂不计税费、滑点、汇率或境内溢价。
- 真实信号取 180 天内每段首次记录，要求美东 16:30 至下一交易日开盘前生成；旧版和 V2 分开。真实记录可重叠，网站记录不等同实际成交。历史研究中相对入场的最差收盘浮亏不是盘中损失或峰谷最大回撤。按年份分段仅为稳定性观察，并非严格样本外；历史数据可能修订。
