# portfolio-beta

一个 **WorkBuddy / Claude Skill**：从 IB Gateway（Interactive Brokers）**只读**拉取真实持仓与行情，
生成单文件「组合 Beta 敞口看板」。

它回答四个问题：

1. 组合相对基准到底放大了多少倍？
2. 这个放大是**钱堆出来的**（权重集中）还是 **β 堆出来的**（高弹性标的）？
3. 单券 β 到底可不可信？
4. 现金在其中扮演什么角色——降风险还是只是降弹性？

## 效果

看板为单个自包含 HTML（零外链、离线可开、无 JS），固定九个区块：

```
表头元信息 → 6 张 KPI → 01 持仓构成（含现金行）
→ 02 个券 β 小倍数折线 → 03 组合 β vs 基准
→ 04 权重 vs β 贡献 → 05 滚动 60 日 β → 06 明细表
→ 结论 → 口径页脚 + 免责声明
```

## 前置条件

- Python 3.9+
- `ibapi`（`pip install ibapi`）
- IB Gateway 或 TWS 已启动并登录，`Configure → Settings → API → Settings` 中勾选
  **Enable ActiveX and Socket Clients**
- 端口：IB Gateway **4001**（模拟盘 4002）；TWS 实盘 7496 / 模拟盘 7497

## 安装

把本仓库整个目录放到 skill 目录下：

```bash
git clone https://github.com/Trictincy/portfolio-beta.git \
  ~/.workbuddy/skills/portfolio-beta
```

（项目级安装则放到 `<project>/.workbuddy/skills/portfolio-beta`。）

## 使用

```bash
S=~/.workbuddy/skills/portfolio-beta/scripts

# 1. 网关预检
python3 $S/run.py --check-gateway --port 4001

# 2. 全流程：拉数 → 算 β → 渲染看板
python3 $S/run.py --out ./beta-out --port 4001
```

换基准不必重拉行情：

```bash
python3 $S/beta_calc.py   --out ./beta-out --benchmark SPY --windows 6M,1Y,2Y
python3 $S/build_board.py --out ./beta-out
```

常用参数：

| 参数 | 默认 | 说明 |
|---|---|---|
| `--port` | `4001` | 网关端口（TWS 用 7496 / 7497） |
| `--client-id` | `147` | 被占用时换一个 |
| `--benchmark` | `QQQ` | 基准 |
| `--ref` | `SPY` | 参照指数，用于推算「隐含对宽基市场的 β」 |
| `--windows` | `6M,1Y,2Y` | 多窗口对比（交易日 126 / 252 / 504） |
| `--years` | `3 Y` | 历史长度 |
| `--fx-hkd` | `0.128` | 港股折算汇率（联系汇率区间内误差 <1%） |

## 口径（决定结论对错）

- **现金按 β=0 计入**：组合日收益 = Σ(wᵢ·rᵢ)，w 以**净值**为分母，现金那部分收益恒为 0。
  因此 `组合 β = 股票仓 β × 股票敞口`，两者比值就是现金的摊薄幅度。
- **两种 β 都报**：净值口径（含现金，主口径）与股票仓口径（剔除现金、权重归一化）。
- **加权 β 必须等于回归 β**：β 对因变量线性，Σw·β 应等于对组合收益序列回归的结果；
  差 >0.02 说明权重、日期对齐或样本有问题。
- **R² < 0.3 的个券 β 不可用**：只当风格标签，别当对冲参数。港股与美股时段不重叠，
  同日收益的 R² 常接近 0，这是口径缺陷而非「低相关资产」。
- **基准不是市场**：QQQ 对 SPY 的 β 常年 >1，用 QQQ 当尺子会低估对宽基市场的绝对敞口，
  故额外给出 `隐含对 SPY 的 β = 组合 β × 基准对 SPY 的 β`。
- **IB 净值异步刷新**：`NetLiquidation`、`TotalCashValue`、`GrossPositionValue` 三条消息
  刷新时点不同，三者可能相差 1%~2%。脚本按占比归一并在看板脚注告警，**该差额不计入收益**。

公式、阈值、故障排查见 [`references/methodology.md`](references/methodology.md)。

## 目录

```
portfolio-beta/
├── SKILL.md                  skill 定义（触发词、工作流、看板规范、约束）
├── scripts/
│   ├── run.py                预检 + 编排 + 自检
│   ├── fetch_live.py         只读拉持仓/净值/日线 → data/live.json
│   ├── beta_calc.py          多窗口 β / 加权 β / R² / 贡献 / 滚动 β → data/beta.json
│   └── build_board.py        手写 SVG 渲染单文件 HTML
└── references/
    └── methodology.md        公式、阈值、口径陷阱、故障排查
```

## 安全与隐私

- **全程只读**：只用 `reqPositions` / `reqAccountSummary` / `reqHistoricalData`，
  不注册下单接口、不修改账户。
- 看板文案中的标的名称、极值、排名全部由数据生成，仓库内**不含任何账户持仓数据**。
- 生成物（`data/`、`*.html`）默认不入库，见 `.gitignore`。

## 免责声明

以上内容基于公开数据和量化分析，仅供参考，不构成投资建议。市场有风险，投资需谨慎。
任何投资决策应结合个人风险承受能力、资金状况和投资目标独立判断，必要时咨询持牌专业机构。
过往表现不预示未来收益。
