# 地面牵引/回充联调 — 对时与工况交验复核记录

- 报告结构：`trialdesk.report/v1`；证据范围：回放 seq ≤ **14**（14 行，最大 seq 14）
- 参考时间单位：ms；通道配对允许误差：±35.0 ms；必备通道：wheel, tow
- 所有样本时刻均以**闭区间**表达；工况归属保留全部可能集合，不使用中点硬凑。

## 1. 工况交验结论摘要

| 工况 | 时间窗 [起,止) ms | 结论 | assured 配对数 | 联合峰值坐标 | 保留/阻塞 |
|---|---|---|---:|---|---|
| slow | [10000, 10225) | **可交验（含保留项）** | 3 | wheel/W0#19 / tow/T0#44 | 0 阻塞 / 1 保留 |
| loaded | [10225, 10600) | **不具备交验条件** | 0 | — | 2 阻塞 / 0 保留 |
| return | [20000, 20200) | **不具备交验条件** | 0 | — | 3 阻塞 / 0 保留 |

## 2. 正式引用记录（issue）的当时依据与当前复核

### TR-9（issue seq 4，引用工况 `slow`）

- 当前复核：**维持引用**；需重新交验：否；触发证据 seq：[7, 8, 9]
- 影响说明：TR-9 引用的 slow 样本与通道依据在当前证据下仍然成立
- 已冻结的引用时依据（seq≤3）：几何依据支持引用工况＝**True**，当时可 assured 配对＝**True**，使用锚点 ['s1', 's1']
  - 当时两引用坐标区间距离：最近 0.0 ms，最远 16.072 ms（误差 ±35.0），assured=True
  - 当时依据 wheel `wheel/W0#19`：区间 [10171.973, 10188.027]，当时分段下保证工况=slow，可能=['slow']
    - 注：样本号→tick/值的 batch 记录 seq=[5] 在 issue seq4 之后才送入回放流；引用本身先给出了样本坐标，这里用原始标签台账补全映射，但对时区间只用引用前已送达的锚点
  - 当时依据 tow `tow/T0#44`：区间 [10171.955, 10188.045]，当时分段下保证工况=slow，可能=['slow']
    - 注：样本号→tick/值的 batch 记录 seq=[6] 在 issue seq4 之后才送入回放流；引用本身先给出了样本坐标，这里用原始标签台账补全映射，但对时区间只用引用前已送达的锚点
- 当前各引用坐标状态：
  - `wheel/W0#19` → **仍支持**；当前区间 [10175.994, 10184.006]，保证工况=slow，可能=['slow']
  - `tow/T0#44` → **仍支持**；当前区间 [10175.99, 10184.01]，保证工况=slow，可能=['slow']
- 当前引用坐标配对：最近 0.0 / 最远 8.016 ms，assured=True，confident_merge=True

## 3. 开机号更正（retag）与待重验片段

_无 retag。_

## 4. 工况明细：实际样本、区间、配对、峰值

### 工况 `slow` [10000, 10225) — 可交验（含保留项）
- 通道 **wheel**（boot ['W0']）：保证在段内样本 [17, 18, 19, 20]；跨边界/不确定样本 []
  - 实际连续段(runs)：[{'first': 17, 'last': 20, 'count': 4}]；断口 0 处
- 通道 **tow**（boot ['T0']）：保证在段内样本 [43, 44, 45]；跨边界/不确定样本 []
  - 实际连续段(runs)：[{'first': 43, 'last': 52, 'count': 10}]；断口 0 处
- 峰值 **wheel**：24 @ ['wheel/W0#19']
- 峰值 **tow**：150 @ ['tow/T0#44']
- **联合峰值结论**：在工况 slow 内，wheel/W0#19=24 与 tow/T0#44=150 为允许误差 ±35.0ms 内唯一可保证对齐的同段联合峰值
- 可保证对齐并同段的样本对：
  - wheel/W0#18 ↔ tow/T0#43：最远偏差 8.032 ms ≤ 35.0，唯一配对=True
  - wheel/W0#19 ↔ tow/T0#44：最远偏差 8.016 ms ≤ 35.0，唯一配对=True
  - wheel/W0#20 ↔ tow/T0#45：最远偏差 8.0 ms ≤ 35.0，唯一配对=True
- 配对本身仅“可能”在误差内、**不得当作确定同刻硬合并**的样本对：
  - wheel/W0#17 ↔ tow/T0#43：最近 31.962 / 最远 48.038 ms，assured=False，共同可能工况=['slow']
  - wheel/W0#19 ↔ tow/T0#43：最近 31.974 / 最远 48.026 ms，assured=False，共同可能工况=['slow']
  - wheel/W0#18 ↔ tow/T0#44：最近 31.978 / 最远 48.022 ms，assured=False，共同可能工况=['slow']
  - wheel/W0#20 ↔ tow/T0#44：最近 31.99 / 最远 48.01 ms，assured=False，共同可能工况=['slow']
  - wheel/W0#19 ↔ tow/T0#45：最近 31.994 / 最远 48.006 ms，assured=False，共同可能工况=['slow']
- 保留项：
  - [close_without_values] close(seq 10) 声明 W0#17..21 已交付，但缺少数值样本 [21]
- 需等待/补交的材料：
  - ⏳ wheel/W0 样本 21 的 batch 数值

### 工况 `loaded` [10225, 10600) — 不具备交验条件
- 通道 **wheel**（boot []）：保证在段内样本 []；跨边界/不确定样本 []
- 通道 **tow**（boot ['T0']）：保证在段内样本 [46, 47, 48, 49, 50, 51, 52]；跨边界/不确定样本 []
  - 实际连续段(runs)：[{'first': 43, 'last': 52, 'count': 10}]；断口 0 处
- 峰值 **wheel**：段内无保证样本
- 峰值 **tow**：88 @ ['tow/T0#50']
- 联合峰值：各通道峰值样本未在允许误差内 assured 配对，不能作出多通道同段峰值结论
- 阻塞项：
  - [no_channel_evidence] wheel 在工况 loaded 没有任何可定位且保证在段内的实际 batch 样本
  - [no_confident_cross_channel_pair] 工况 loaded 内没有在 ±35.0ms 内可唯一保证对齐、且双方都保证属于本工况的通道样本对
- 需等待/补交的材料：
  - ⏳ wheel 在 loaded 时段的 batch 数值、close 交付或对应对时锚点
  - ⏳ 收窄对时区间的同步脉冲，或核对窗口/允许误差与工况边界

### 工况 `return` [20000, 20200) — 不具备交验条件
- 通道 **wheel**（boot []）：保证在段内样本 []；跨边界/不确定样本 []
- 通道 **tow**（boot []）：保证在段内样本 []；跨边界/不确定样本 []
- 峰值 **wheel**：段内无保证样本
- 峰值 **tow**：段内无保证样本
- 联合峰值：各通道峰值样本未在允许误差内 assured 配对，不能作出多通道同段峰值结论
- 阻塞项：
  - [no_channel_evidence] wheel 在工况 return 没有任何可定位且保证在段内的实际 batch 样本
  - [no_channel_evidence] tow 在工况 return 没有任何可定位且保证在段内的实际 batch 样本
  - [no_confident_cross_channel_pair] 工况 return 内没有在 ±35.0ms 内可唯一保证对齐、且双方都保证属于本工况的通道样本对
- 需等待/补交的材料：
  - ⏳ wheel 在 return 时段的 batch 数值、close 交付或对应对时锚点
  - ⏳ tow 在 return 时段的 batch 数值、close 交付或对应对时锚点
  - ⏳ 收窄对时区间的同步脉冲，或核对窗口/允许误差与工况边界

## 5. 待材料清单（跨工况汇总）

- [hold] 工况 slow `close_without_values`：wheel/W0 样本 21 的 batch 数值
- [blocker] 工况 loaded `no_channel_evidence`：wheel 在 loaded 时段的 batch 数值、close 交付或对应对时锚点
- [blocker] 工况 loaded `no_confident_cross_channel_pair`：收窄对时区间的同步脉冲，或核对窗口/允许误差与工况边界
- [blocker] 工况 return `no_channel_evidence`：wheel 在 return 时段的 batch 数值、close 交付或对应对时锚点
- [blocker] 工况 return `no_channel_evidence`：tow 在 return 时段的 batch 数值、close 交付或对应对时锚点
- [blocker] 工况 None `boot_unanchored` ['wheel/W1#1', 'wheel/W1#2', 'wheel/W1#3']：wheel/W1 整段缺少 sync+ground 对时证据，需补同步脉冲/参考时间

## 6. 对时锚点（设备/开机段 → 地面参考）

| 时钟坐标 | 模数 | tick 周期 ms | ppm | 锚点数 | 锚点(pulse/tick→ms±err, seq) |
|---|---:|---:|---:|---:|---|
| tow/T0 | 1024 | 5 | 250 | 2 | s1:802.0→10000.0±8.0(sync seq3/g seq1); s2:846.0→10220.0±4.0(sync seq9/g seq7) |
| wheel/W0 | 256 | 10 | 150 | 2 | s1:240.0→10000.0±8.0(sync seq2/g seq1); s2:6.0→10220.0±4.0(sync seq8/g seq7) |
| wheel/W1 | 256 | 10 | 150 | 0 | 无可用锚点 |

## 7. 全部样本区间与溯源索引

| 坐标 | 值 | 区间 ms | 区间状态 | 保证工况 | 可能位置 | 交付 seq/包 |
|---|---:|---|---|---|---|---|
| tow/T0#43 | 90 | [10135.98, 10144.02] ms | anchored | slow | slow | seq6 |
| tow/T0#44 | 150 | [10175.99, 10184.01] ms | anchored | slow | slow | seq6 |
| tow/T0#45 | 82 | [10216.0, 10224.0] ms | anchored | slow | slow | seq6 |
| tow/T0#46 | 74 | [10255.99, 10264.01] ms | anchored | loaded | loaded | seq6 |
| tow/T0#47 | 73 | [10315.975, 10324.025] ms | anchored | loaded | loaded | seq11 |
| tow/T0#48 | 75 | [10355.965, 10364.035] ms | anchored | loaded | loaded | seq11 |
| tow/T0#49 | 82 | [10395.955, 10404.045] ms | anchored | loaded | loaded | seq11 |
| tow/T0#50 | 88 | [10435.945, 10444.055] ms | anchored | loaded | loaded | seq11 |
| tow/T0#51 | 85 | [10475.935, 10484.065] ms | anchored | loaded | loaded | seq11 |
| tow/T0#52 | 60 | [10515.925, 10524.075] ms | anchored | loaded | loaded | seq11 |
| wheel/W0#17 | 11 | [10095.982, 10104.018] ms | anchored | slow | slow | seq5 |
| wheel/W0#18 | 18 | [10135.988, 10144.012] ms | anchored | slow | slow | seq5 |
| wheel/W0#19 | 24 | [10175.994, 10184.006] ms | anchored | slow | slow | seq5 |
| wheel/W0#20 | 13 | [10216.0, 10224.0] ms | anchored | slow | slow | seq5 |
| wheel/W1#1 | 8 | 不可定位(unanchored) | unanchored | — |  | seq14 |
| wheel/W1#2 | 9 | 不可定位(unanchored) | unanchored | — |  | seq14 |
| wheel/W1#3 | 10 | 不可定位(unanchored) | unanchored | — |  | seq14 |

> 复核方法：区间由每个 sync+ground 锚点按 period_ms 与 ±ppm 漂移分别前/后传播后取交集；新增可靠脉冲只会收窄交集，交集为空即证据冲突。arrived_ms/网关收到时刻不参与采样时刻计算。
