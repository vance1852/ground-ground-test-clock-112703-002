# 地面牵引/回充联调 — 对时与工况交验复核记录

- 报告结构：`trialdesk.report/v1`；证据范围：回放 seq ≤ **24**（24 行，最大 seq 24）
- 参考时间单位：ms；通道配对允许误差：±35.0 ms；必备通道：wheel, tow
- 已应用的 handoff 分段修订：seq 15 slow|loaded 边界 10225→10174
- 所有样本时刻均以**闭区间**表达；工况归属保留全部可能集合，不使用中点硬凑。

## 1. 工况交验结论摘要

| 工况 | 时间窗 [起,止) ms | 结论 | assured 配对数 | 联合峰值坐标 | 保留/阻塞 |
|---|---|---|---:|---|---|
| slow | [10000, 10174) | **可交验（含保留项）** | 1 | wheel/W0#18 / tow/T0#43 | 0 阻塞 / 1 保留 |
| loaded | [10174, 10600) | **可交验** | 3 | wheel/W0#19 / tow/T0#44 | 无 |
| return | [20000, 20200) | **可交验（含保留项）** | 3 | — | 0 阻塞 / 4 保留 |

## 2. 正式引用记录（issue）的当时依据与当前复核

### TR-9（issue seq 4，引用工况 `slow`）

- 当前复核：**受影响/需重新交验**；需重新交验：是；触发证据 seq：[7, 8, 9, 15]
- 影响说明：wheel wheel/W0#19 当前唯一保证属于 loaded，不再属于引用工况 slow；tow tow/T0#44 当前唯一保证属于 loaded，不再属于引用工况 slow
- 已冻结的引用时依据（seq≤3）：几何依据支持引用工况＝**True**，当时可 assured 配对＝**True**，使用锚点 ['s1', 's1']
  - 当时两引用坐标区间距离：最近 0.0 ms，最远 16.072 ms（误差 ±35.0），assured=True
  - 当时依据 wheel `wheel/W0#19`：区间 [10171.973, 10188.027]，当时分段下保证工况=slow，可能=['slow']
    - 注：样本号→tick/值的 batch 记录 seq=[5] 在 issue seq4 之后才送入回放流；引用本身先给出了样本坐标，这里用原始标签台账补全映射，但对时区间只用引用前已送达的锚点
  - 当时依据 tow `tow/T0#44`：区间 [10171.955, 10188.045]，当时分段下保证工况=slow，可能=['slow']
    - 注：样本号→tick/值的 batch 记录 seq=[6] 在 issue seq4 之后才送入回放流；引用本身先给出了样本坐标，这里用原始标签台账补全映射，但对时区间只用引用前已送达的锚点
- 当前各引用坐标状态：
  - `wheel/W0#19` → **工况已改变**；当前区间 [10175.994, 10184.006]，保证工况=loaded，可能=['loaded']
  - `tow/T0#44` → **工况已改变**；当前区间 [10175.99, 10184.01]，保证工况=loaded，可能=['loaded']
- 当前引用坐标配对：最近 0.0 / 最远 8.016 ms，assured=True，confident_merge=True

## 3. 开机号更正（retag）与待重验片段

- seq 24 包 `w-77`（包记录 seq 23）：`wheel/W1#21` → **`wheel/W0#21`**；新区间 [10255.994, 10264.006]，可能工况 ['loaded']；需重验工况 ['loaded']；波及正式引用 无

## 4. 工况明细：实际样本、区间、配对、峰值

### 工况 `slow` [10000, 10174) — 可交验（含保留项）
- 通道 **wheel**（boot ['W0']）：保证在段内样本 [17, 18]；跨边界/不确定样本 []
  - 实际连续段(runs)：[{'first': 17, 'last': 21, 'count': 5}]；断口 0 处
- 通道 **tow**（boot ['T0']）：保证在段内样本 [43]；跨边界/不确定样本 []
  - 实际连续段(runs)：[{'first': 43, 'last': 52, 'count': 10}]；断口 0 处
- 峰值 **wheel**：18 @ ['wheel/W0#18']
- 峰值 **tow**：90 @ ['tow/T0#43']
- **联合峰值结论**：在工况 slow 内，wheel/W0#18=18 与 tow/T0#43=90 为允许误差 ±35.0ms 内唯一可保证对齐的同段联合峰值
- 可保证对齐并同段的样本对：
  - wheel/W0#18 ↔ tow/T0#43：最远偏差 8.032 ms ≤ 35.0，唯一配对=True
- 配对本身仅“可能”在误差内、**不得当作确定同刻硬合并**的样本对：
  - wheel/W0#17 ↔ tow/T0#43：最近 31.962 / 最远 48.038 ms，assured=False，共同可能工况=['slow']
- 保留项：
  - [citation_needs_reverification] 正式引用 TR-9(issue seq 4) 的结论受新证据影响：wheel wheel/W0#19 当前唯一保证属于 loaded，不再属于引用工况 slow；tow tow/T0#44 当前唯一保证属于 loaded，不再属于引用工况 slow
- 需等待/补交的材料：
  - ⏳ 重新核定并换发/更正 TR-9；原 issue seq 4 的引用时依据已冻结保留，不得直接改写历史记录

### 工况 `loaded` [10174, 10600) — 可交验
- 通道 **wheel**（boot ['W0']）：保证在段内样本 [19, 20, 21]；跨边界/不确定样本 []
  - 实际连续段(runs)：[{'first': 17, 'last': 21, 'count': 5}]；断口 0 处
- 通道 **tow**（boot ['T0']）：保证在段内样本 [44, 45, 46, 47, 48, 49, 50, 51, 52]；跨边界/不确定样本 []
  - 实际连续段(runs)：[{'first': 43, 'last': 52, 'count': 10}]；断口 0 处
- 峰值 **wheel**：24 @ ['wheel/W0#19']
- 峰值 **tow**：150 @ ['tow/T0#44']
- **联合峰值结论**：在工况 loaded 内，wheel/W0#19=24 与 tow/T0#44=150 为允许误差 ±35.0ms 内唯一可保证对齐的同段联合峰值
- 可保证对齐并同段的样本对：
  - wheel/W0#19 ↔ tow/T0#44：最远偏差 8.016 ms ≤ 35.0，唯一配对=True
  - wheel/W0#20 ↔ tow/T0#45：最远偏差 8.0 ms ≤ 35.0，唯一配对=True
  - wheel/W0#21 ↔ tow/T0#46：最远偏差 8.016 ms ≤ 35.0，唯一配对=True
- 配对本身仅“可能”在误差内、**不得当作确定同刻硬合并**的样本对：
  - wheel/W0#20 ↔ tow/T0#44：最近 31.99 / 最远 48.01 ms，assured=False，共同可能工况=['loaded']
  - wheel/W0#20 ↔ tow/T0#46：最近 31.99 / 最远 48.01 ms，assured=False，共同可能工况=['loaded']
  - wheel/W0#19 ↔ tow/T0#45：最近 31.994 / 最远 48.006 ms，assured=False，共同可能工况=['loaded']
  - wheel/W0#21 ↔ tow/T0#45：最近 31.994 / 最远 48.006 ms，assured=False，共同可能工况=['loaded']

### 工况 `return` [20000, 20200) — 可交验（含保留项）
- 通道 **wheel**（boot ['W1']）：保证在段内样本 [2, 3, 4]；跨边界/不确定样本 [1, 5]
  - 实际连续段(runs)：[{'first': 1, 'last': 6, 'count': 6}]；断口 0 处
- 通道 **tow**（boot ['T1']）：保证在段内样本 [2, 3, 4]；跨边界/不确定样本 [1, 5]
  - 实际连续段(runs)：[{'first': 1, 'last': 5, 'count': 5}]；断口 0 处
- 峰值 **wheel**：11 @ ['wheel/W1#4']
- 峰值 **tow**：84 @ ['tow/T1#2']
- 联合峰值：各通道峰值样本未在允许误差内 assured 配对，不能作出多通道同段峰值结论
- 可保证对齐并同段的样本对：
  - wheel/W1#2 ↔ tow/T1#2：最远偏差 4.02 ms ≤ 35.0，唯一配对=True
  - wheel/W1#3 ↔ tow/T1#3：最远偏差 4.04 ms ≤ 35.0，唯一配对=True
  - wheel/W1#4 ↔ tow/T1#4：最远偏差 4.059 ms ≤ 35.0，唯一配对=True
- 通道上可 assured 对齐、但时间区间跨工况边界，**工况归属须保留不确定**的样本对：
  - wheel/W1#1 ↔ tow/T1#1：最远偏差 4.0 ms ≤ 35.0，唯一配对=True；共同可能工况=['return']
  - wheel/W1#5 ↔ tow/T1#5：最远偏差 4.08 ms ≤ 35.0，唯一配对=True；共同可能工况=['return']
- 保留项：
  - [boundary_interval] tow/T1#1 时间区间 [19998.0, 20002.0] 跨越工况边界，可能工况=['return', '__outside__']
  - [boundary_interval] tow/T1#5 时间区间 [20197.95, 20202.05] 跨越工况边界，可能工况=['return', '__outside__']
  - [boundary_interval] wheel/W1#1 时间区间 [19998.0, 20002.0] 跨越工况边界，可能工况=['return', '__outside__']
  - [boundary_interval] wheel/W1#5 时间区间 [20197.97, 20202.03] 跨越工况边界，可能工况=['return', '__outside__']
- 需等待/补交的材料：
  - ⏳ 边界附近误差更小的 ground 或新的 sync 锚点；在收窄前保留全部可能工况

## 5. 待材料清单（跨工况汇总）

- [hold] 工况 slow `citation_needs_reverification` ['wheel/W0#19', 'tow/T0#44']：重新核定并换发/更正 TR-9；原 issue seq 4 的引用时依据已冻结保留，不得直接改写历史记录
- [hold] 工况 return `boundary_interval` ['tow/T1#1']：边界附近误差更小的 ground 或新的 sync 锚点；在收窄前保留全部可能工况
- [hold] 工况 return `boundary_interval` ['tow/T1#5']：边界附近误差更小的 ground 或新的 sync 锚点；在收窄前保留全部可能工况
- [hold] 工况 return `boundary_interval` ['wheel/W1#1']：边界附近误差更小的 ground 或新的 sync 锚点；在收窄前保留全部可能工况
- [hold] 工况 return `boundary_interval` ['wheel/W1#5']：边界附近误差更小的 ground 或新的 sync 锚点；在收窄前保留全部可能工况

## 6. 对时锚点（设备/开机段 → 地面参考）

| 时钟坐标 | 模数 | tick 周期 ms | ppm | 锚点数 | 锚点(pulse/tick→ms±err, seq) |
|---|---:|---:|---:|---:|---|
| tow/T0 | 1024 | 5 | 250 | 2 | s1:802.0→10000.0±8.0(sync seq3/g seq1); s2:846.0→10220.0±4.0(sync seq9/g seq7) |
| tow/T1 | 1024 | 5 | 250 | 1 | s3:72.0→20000.0±2.0(sync seq18/g seq16) |
| wheel/W0 | 256 | 10 | 150 | 2 | s1:240.0→10000.0±8.0(sync seq2/g seq1); s2:6.0→10220.0±4.0(sync seq8/g seq7) |
| wheel/W1 | 256 | 10 | 150 | 1 | s3:6.0→20000.0±2.0(sync seq17/g seq16) |

## 7. 全部样本区间与溯源索引

| 坐标 | 值 | 区间 ms | 区间状态 | 保证工况 | 可能位置 | 交付 seq/包 |
|---|---:|---|---|---|---|---|
| tow/T0#43 | 90 | [10135.98, 10144.02] ms | anchored | slow | slow | seq6 |
| tow/T0#44 | 150 | [10175.99, 10184.01] ms | anchored | loaded | loaded | seq6 |
| tow/T0#45 | 82 | [10216.0, 10224.0] ms | anchored | loaded | loaded | seq6 |
| tow/T0#46 | 74 | [10255.99, 10264.01] ms | anchored | loaded | loaded | seq6 |
| tow/T0#47 | 73 | [10315.975, 10324.025] ms | anchored | loaded | loaded | seq11 |
| tow/T0#48 | 75 | [10355.965, 10364.035] ms | anchored | loaded | loaded | seq11 |
| tow/T0#49 | 82 | [10395.955, 10404.045] ms | anchored | loaded | loaded | seq11 |
| tow/T0#50 | 88 | [10435.945, 10444.055] ms | anchored | loaded | loaded | seq11 |
| tow/T0#51 | 85 | [10475.935, 10484.065] ms | anchored | loaded | loaded | seq11 |
| tow/T0#52 | 60 | [10515.925, 10524.075] ms | anchored | loaded | loaded | seq11 |
| tow/T1#1 | 81 | [19998.0, 20002.0] ms | anchored | — | return,__outside__ | seq20 |
| tow/T1#2 | 84 | [20047.987, 20052.013] ms | anchored | return | return | seq20 |
| tow/T1#3 | 70 | [20097.975, 20102.025] ms | anchored | return | return | seq20 |
| tow/T1#4 | 62 | [20147.963, 20152.037] ms | anchored | return | return | seq20 |
| tow/T1#5 | 45 | [20197.95, 20202.05] ms | anchored | — | return,__outside__ | seq20 |
| wheel/W0#17 | 11 | [10095.982, 10104.018] ms | anchored | slow | slow | seq5 |
| wheel/W0#18 | 18 | [10135.988, 10144.012] ms | anchored | slow | slow | seq5 |
| wheel/W0#19 | 24 | [10175.994, 10184.006] ms | anchored | loaded | loaded | seq5 |
| wheel/W0#20 | 13 | [10216.0, 10224.0] ms | anchored | loaded | loaded | seq5 |
| wheel/W0#21 | 16 | [10255.994, 10264.006] ms | anchored | loaded | loaded | seq23/w-77(retag)；到达 20840（滞后区间上界 10575.994 ms） |
| wheel/W1#1 | 8 | [19998.0, 20002.0] ms | anchored | — | return,__outside__ | seq14 |
| wheel/W1#2 | 9 | [20047.993, 20052.007] ms | anchored | return | return | seq14 |
| wheel/W1#3 | 10 | [20097.985, 20102.015] ms | anchored | return | return | seq14 |
| wheel/W1#4 | 11 | [20147.978, 20152.022] ms | anchored | return | return | seq19 |
| wheel/W1#5 | 10 | [20197.97, 20202.03] ms | anchored | — | return,__outside__ | seq19 |
| wheel/W1#6 | 9 | [20247.963, 20252.037] ms | anchored | — | __outside__ | seq19 |

> 复核方法：区间由每个 sync+ground 锚点按 period_ms 与 ±ppm 漂移分别前/后传播后取交集；新增可靠脉冲只会收窄交集，交集为空即证据冲突。arrived_ms/网关收到时刻不参与采样时刻计算。
