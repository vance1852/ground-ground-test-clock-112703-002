# 地面牵引/回充联调 — 对时与工况交验复核记录

- 报告结构：`trialdesk.report/v1`；证据范围：回放 seq ≤ **8**（8 行，最大 seq 8）
- 参考时间单位：ms；通道配对允许误差：±35.0 ms；必备通道：wheel, tow
- 所有样本时刻均以**闭区间**表达；工况归属保留全部可能集合，不使用中点硬凑。

## 1. 工况交验结论摘要

| 工况 | 时间窗 [起,止) ms | 结论 | assured 配对数 | 联合峰值坐标 | 保留/阻塞 |
|---|---|---|---:|---|---|
| slow | [10000, 10225) | **可交验（含保留项）** | 2 | wheel/W0#19 / tow/T0#44 | 0 阻塞 / 1 保留 |
| loaded | [10225, 10600) | **不具备交验条件** | 0 | — | 2 阻塞 / 1 保留 |
| return | [20000, 20200) | **不具备交验条件** | 0 | — | 3 阻塞 / 0 保留 |

## 2. 正式引用记录（issue）的当时依据与当前复核

### TR-9（issue seq 4，引用工况 `slow`）

- 当前复核：**维持引用**；需重新交验：否；触发证据 seq：[7, 8]
- 影响说明：TR-9 引用的 slow 样本与通道依据在当前证据下仍然成立
- 已冻结的引用时依据（seq≤3）：几何依据支持引用工况＝**True**，当时可 assured 配对＝**True**，使用锚点 ['s1', 's1']
  - 当时两引用坐标区间距离：最近 0.0 ms，最远 16.072 ms（误差 ±35.0），assured=True
  - 当时依据 wheel `wheel/W0#19`：区间 [10171.973, 10188.027]，当时分段下保证工况=slow，可能=['slow']
    - 注：样本号→tick/值的 batch 记录 seq=[5] 在 issue seq4 之后才送入回放流；引用本身先给出了样本坐标，这里用原始标签台账补全映射，但对时区间只用引用前已送达的锚点
  - 当时依据 tow `tow/T0#44`：区间 [10171.955, 10188.045]，当时分段下保证工况=slow，可能=['slow']
    - 注：样本号→tick/值的 batch 记录 seq=[6] 在 issue seq4 之后才送入回放流；引用本身先给出了样本坐标，这里用原始标签台账补全映射，但对时区间只用引用前已送达的锚点
- 当前各引用坐标状态：
  - `wheel/W0#19` → **仍支持**；当前区间 [10175.994, 10184.006]，保证工况=slow，可能=['slow']
  - `tow/T0#44` → **仍支持**；当前区间 [10171.955, 10188.045]，保证工况=slow，可能=['slow']
- 当前引用坐标配对：最近 0.0 / 最远 12.051 ms，assured=True，confident_merge=True

## 3. 开机号更正（retag）与待重验片段

_无 retag。_

## 4. 工况明细：实际样本、区间、配对、峰值

### 工况 `slow` [10000, 10225) — 可交验（含保留项）
- 通道 **wheel**（boot ['W0']）：保证在段内样本 [17, 18, 19, 20]；跨边界/不确定样本 []
  - 实际连续段(runs)：[{'first': 17, 'last': 20, 'count': 4}]；断口 0 处
- 通道 **tow**（boot ['T0']）：保证在段内样本 [43, 44]；跨边界/不确定样本 [45]
  - 实际连续段(runs)：[{'first': 43, 'last': 46, 'count': 4}]；断口 0 处
- 峰值 **wheel**：24 @ ['wheel/W0#19']
- 峰值 **tow**：150 @ ['tow/T0#44']
- **联合峰值结论**：在工况 slow 内，wheel/W0#19=24 与 tow/T0#44=150 为允许误差 ±35.0ms 内唯一可保证对齐的同段联合峰值
- 可保证对齐并同段的样本对：
  - wheel/W0#18 ↔ tow/T0#43：最远偏差 12.047 ms ≤ 35.0，唯一配对=True
  - wheel/W0#19 ↔ tow/T0#44：最远偏差 12.051 ms ≤ 35.0，唯一配对=True
- 通道上可 assured 对齐、但时间区间跨工况边界，**工况归属须保留不确定**的样本对：
  - wheel/W0#20 ↔ tow/T0#45：最远偏差 12.055 ms ≤ 35.0，唯一配对=True；共同可能工况=['slow']
- 配对本身仅“可能”在误差内、**不得当作确定同刻硬合并**的样本对：
  - wheel/W0#19 ↔ tow/T0#45：最近 27.939 / 最远 52.061 ms，assured=False，共同可能工况=['slow']
  - wheel/W0#18 ↔ tow/T0#44：最近 27.943 / 最远 52.057 ms，assured=False，共同可能工况=['slow']
  - wheel/W0#17 ↔ tow/T0#43：最近 27.947 / 最远 52.053 ms，assured=False，共同可能工况=['slow']
  - wheel/W0#20 ↔ tow/T0#44：最近 27.955 / 最远 52.045 ms，assured=False，共同可能工况=['slow']
  - wheel/W0#19 ↔ tow/T0#43：最近 27.959 / 最远 52.041 ms，assured=False，共同可能工况=['slow']
- 保留项：
  - [boundary_interval] tow/T0#45 时间区间 [10211.945, 10228.055] 跨越工况边界，可能工况=['slow', 'loaded']
- 需等待/补交的材料：
  - ⏳ 边界附近误差更小的 ground 或新的 sync 锚点；在收窄前保留全部可能工况

### 工况 `loaded` [10225, 10600) — 不具备交验条件
- 通道 **wheel**（boot []）：保证在段内样本 []；跨边界/不确定样本 []
- 通道 **tow**（boot ['T0']）：保证在段内样本 [46]；跨边界/不确定样本 [45]
  - 实际连续段(runs)：[{'first': 43, 'last': 46, 'count': 4}]；断口 0 处
- 峰值 **wheel**：段内无保证样本
- 峰值 **tow**：74 @ ['tow/T0#46']；注意若纳入边界可能样本，更高值=[{'coordinate': 'tow/T0#45', 'value': 82, 'interval_ms': [10211.945, 10228.055], 'possible_phases': ['slow', 'loaded']}]
- 联合峰值：各通道峰值样本未在允许误差内 assured 配对，不能作出多通道同段峰值结论
- 阻塞项：
  - [no_channel_evidence] wheel 在工况 loaded 没有任何可定位且保证在段内的实际 batch 样本
  - [no_confident_cross_channel_pair] 工况 loaded 内没有在 ±35.0ms 内可唯一保证对齐、且双方都保证属于本工况的通道样本对
- 保留项：
  - [boundary_interval] tow/T0#45 时间区间 [10211.945, 10228.055] 跨越工况边界，可能工况=['slow', 'loaded']
- 需等待/补交的材料：
  - ⏳ wheel 在 loaded 时段的 batch 数值、close 交付或对应对时锚点
  - ⏳ 收窄对时区间的同步脉冲，或核对窗口/允许误差与工况边界
  - ⏳ 边界附近误差更小的 ground 或新的 sync 锚点；在收窄前保留全部可能工况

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

- [hold] 工况 slow `boundary_interval` ['tow/T0#45']：边界附近误差更小的 ground 或新的 sync 锚点；在收窄前保留全部可能工况
- [blocker] 工况 loaded `no_channel_evidence`：wheel 在 loaded 时段的 batch 数值、close 交付或对应对时锚点
- [blocker] 工况 loaded `no_confident_cross_channel_pair`：收窄对时区间的同步脉冲，或核对窗口/允许误差与工况边界
- [blocker] 工况 return `no_channel_evidence`：wheel 在 return 时段的 batch 数值、close 交付或对应对时锚点
- [blocker] 工况 return `no_channel_evidence`：tow 在 return 时段的 batch 数值、close 交付或对应对时锚点

## 6. 对时锚点（设备/开机段 → 地面参考）

| 时钟坐标 | 模数 | tick 周期 ms | ppm | 锚点数 | 锚点(pulse/tick→ms±err, seq) |
|---|---:|---:|---:|---:|---|
| tow/T0 | 1024 | 5 | 250 | 1 | s1:802.0→10000.0±8.0(sync seq3/g seq1) |
| wheel/W0 | 256 | 10 | 150 | 2 | s1:240.0→10000.0±8.0(sync seq2/g seq1); s2:6.0→10220.0±4.0(sync seq8/g seq7) |

## 7. 全部样本区间与溯源索引

| 坐标 | 值 | 区间 ms | 区间状态 | 保证工况 | 可能位置 | 交付 seq/包 |
|---|---:|---|---|---|---|---|
| tow/T0#43 | 90 | [10131.965, 10148.035] ms | anchored | slow | slow | seq6 |
| tow/T0#44 | 150 | [10171.955, 10188.045] ms | anchored | slow | slow | seq6 |
| tow/T0#45 | 82 | [10211.945, 10228.055] ms | anchored | — | slow,loaded | seq6 |
| tow/T0#46 | 74 | [10251.935, 10268.065] ms | anchored | loaded | loaded | seq6 |
| wheel/W0#17 | 11 | [10095.982, 10104.018] ms | anchored | slow | slow | seq5 |
| wheel/W0#18 | 18 | [10135.988, 10144.012] ms | anchored | slow | slow | seq5 |
| wheel/W0#19 | 24 | [10175.994, 10184.006] ms | anchored | slow | slow | seq5 |
| wheel/W0#20 | 13 | [10216.0, 10224.0] ms | anchored | slow | slow | seq5 |

> 复核方法：区间由每个 sync+ground 锚点按 period_ms 与 ±ppm 漂移分别前/后传播后取交集；新增可靠脉冲只会收窄交集，交集为空即证据冲突。arrived_ms/网关收到时刻不参与采样时刻计算。
