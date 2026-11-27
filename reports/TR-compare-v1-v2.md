# 前后两版工况记录比较（带原始设备/开机段/采样号溯源）

- 旧版证据 seq≤14；新版 seq≤24；共 **36** 项变化。

| 类别 | 说明 | 溯源坐标 |
|---|---|---|
| 证据范围 | 证据范围 seq≤14（14 行） → seq≤24（24 行） | — |
| 工况时间窗 | 工况 loaded 时间窗 [10225, 10600] → [10174, 10600] | handoff seq 15 |
| 工况时间窗 | 工况 slow 时间窗 [10000, 10225] → [10000, 10174] | handoff seq 15 |
| 新增样本 | 新增样本 tow/T1#1=81，区间 [19998.0, 20002.0]，保证工况=None，可能=['return'] | tow/T1#1 |
| 新增样本 | 新增样本 tow/T1#2=84，区间 [20047.987, 20052.013]，保证工况=return，可能=['return'] | tow/T1#2 |
| 新增样本 | 新增样本 tow/T1#3=70，区间 [20097.975, 20102.025]，保证工况=return，可能=['return'] | tow/T1#3 |
| 新增样本 | 新增样本 tow/T1#4=62，区间 [20147.963, 20152.037]，保证工况=return，可能=['return'] | tow/T1#4 |
| 新增样本 | 新增样本 tow/T1#5=45，区间 [20197.95, 20202.05]，保证工况=None，可能=['return'] | tow/T1#5 |
| 新增样本 | 新增样本 wheel/W0#21=16，区间 [10255.994, 10264.006]，保证工况=loaded，可能=['loaded'] | wheel/W0#21 |
| 新增样本 | 新增样本 wheel/W1#4=11，区间 [20147.978, 20152.022]，保证工况=return，可能=['return'] | wheel/W1#4 |
| 新增样本 | 新增样本 wheel/W1#5=10，区间 [20197.97, 20202.03]，保证工况=None，可能=['return'] | wheel/W1#5 |
| 新增样本 | 新增样本 wheel/W1#6=9，区间 [20247.963, 20252.037]，保证工况=None，可能=[] | wheel/W1#6 |
| 样本归属变化 | 样本 tow/T0#44 的 ['assured_phase', 'possible_phases'] 发生变化：{'assured_phase': 'slow', 'possible_phases': ['slow']} → {'assured_phase': 'loaded', 'possible_phases': ['loaded']} | tow/T0#44 |
| 样本归属变化 | 样本 tow/T0#45 的 ['assured_phase', 'possible_phases'] 发生变化：{'assured_phase': 'slow', 'possible_phases': ['slow']} → {'assured_phase': 'loaded', 'possible_phases': ['loaded']} | tow/T0#45 |
| 样本归属变化 | 样本 wheel/W0#19 的 ['assured_phase', 'possible_phases'] 发生变化：{'assured_phase': 'slow', 'possible_phases': ['slow']} → {'assured_phase': 'loaded', 'possible_phases': ['loaded']} | wheel/W0#19 |
| 样本归属变化 | 样本 wheel/W0#20 的 ['assured_phase', 'possible_phases'] 发生变化：{'assured_phase': 'slow', 'possible_phases': ['slow']} → {'assured_phase': 'loaded', 'possible_phases': ['loaded']} | wheel/W0#20 |
| 样本归属变化 | 样本 wheel/W1#1 的 ['interval_ms', 'possible_phases'] 发生变化：{'interval_ms': None, 'possible_phases': []} → {'interval_ms': '[19998.0, 20002.0]ms', 'possible_phases': ['return']} | wheel/W1#1 |
| 样本归属变化 | 样本 wheel/W1#2 的 ['interval_ms', 'assured_phase', 'possible_phases'] 发生变化：{'interval_ms': None, 'assured_phase': None, 'possible_phases': []} → {'interval_ms': '[20047.993, 20052.007]ms', 'assured_phase': 'return', 'possible_phases': ['return']} | wheel/W1#2 |
| 样本归属变化 | 样本 wheel/W1#3 的 ['interval_ms', 'assured_phase', 'possible_phases'] 发生变化：{'interval_ms': None, 'assured_phase': None, 'possible_phases': []} → {'interval_ms': '[20097.985, 20102.015]ms', 'assured_phase': 'return', 'possible_phases': ['return']} | wheel/W1#3 |
| 交验状态 | 工况 loaded 交验状态 blocked → deliverable | loaded |
| 准备/保留项变化 | 工况 loaded 保留/阻塞项变化；新增 0 项，解除 2 项 | loaded |
| 联合峰值 | 工况 loaded 联合峰值坐标 None → {'wheel': 'wheel/W0#19', 'tow': 'tow/T0#44'} | wheel/W0#19<br>tow/T0#44 |
| 新增可对齐对 | 工况 loaded 新增可保证对齐样本对 wheel/W0#19|tow/T0#44 | wheel/W0#19<br>tow/T0#44 |
| 新增可对齐对 | 工况 loaded 新增可保证对齐样本对 wheel/W0#20|tow/T0#45 | wheel/W0#20<br>tow/T0#45 |
| 新增可对齐对 | 工况 loaded 新增可保证对齐样本对 wheel/W0#21|tow/T0#46 | wheel/W0#21<br>tow/T0#46 |
| 交验状态 | 工况 return 交验状态 blocked → deliverable_with_holds | return |
| 准备/保留项变化 | 工况 return 保留/阻塞项变化；新增 4 项，解除 3 项 | tow/T1#1<br>tow/T1#5<br>wheel/W1#1<br>wheel/W1#5 |
| 新增可对齐对 | 工况 return 新增可保证对齐样本对 wheel/W1#2|tow/T1#2 | wheel/W1#2<br>tow/T1#2 |
| 新增可对齐对 | 工况 return 新增可保证对齐样本对 wheel/W1#3|tow/T1#3 | wheel/W1#3<br>tow/T1#3 |
| 新增可对齐对 | 工况 return 新增可保证对齐样本对 wheel/W1#4|tow/T1#4 | wheel/W1#4<br>tow/T1#4 |
| 准备/保留项变化 | 工况 slow 保留/阻塞项变化；新增 1 项，解除 1 项 | tow/T0#44<br>wheel/W0#19 |
| 联合峰值 | 工况 slow 联合峰值坐标 {'wheel': 'wheel/W0#19', 'tow': 'tow/T0#44'} → {'wheel': 'wheel/W0#18', 'tow': 'tow/T0#43'} | wheel/W0#18<br>tow/T0#43 |
| 失去可对齐对 | 工况 slow 失去可保证对齐样本对 wheel/W0#19|tow/T0#44 | wheel/W0#19<br>tow/T0#44 |
| 失去可对齐对 | 工况 slow 失去可保证对齐样本对 wheel/W0#20|tow/T0#45 | wheel/W0#20<br>tow/T0#45 |
| 引用影响 | 正式引用 TR-9 复核结论 upheld → affected：wheel wheel/W0#19 当前唯一保证属于 loaded，不再属于引用工况 slow；tow tow/T0#44 当前唯一保证属于 loaded，不再属于引用工况 slow | wheel/W0#19<br>tow/T0#44 |
| retag 更正 | 包 w-77 开机号由 W1 更正为 W0：片段 wheel/W1#21 移至 wheel/W0#21，相关工况 ['loaded'] 需重新交验 | wheel/W1#21<br>wheel/W0#21 |

