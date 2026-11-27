# 多设备地面试验：对时、区间归属与工况交验工具

试验场地面牵引 / 回充联调的本地回放与交验台。车上轮速、拖车牵引力、地面开始/停止脉冲
分别由独立计数器记录；网线中断期间各设备仍在计数，地面记录仪重启后计数可能从头开始。
本项目在既有**只回放、不改记录**的协议台（`bench.py`）之上，提供纯 Python 3.11 标准库的：

- 对时区间引擎 `reconcile.py`：局部 tick（按“设备 + 开机段”隔离）↔ 地面参考时钟闭区间；
- 交验 CLI `analyze.py`：生成可复核 Markdown/JSON、查看单工况准备情况、增量接入与暂停/恢复、
  比较前后两版工况记录（每条结论可溯源到 设备 / boot / 采样号 / 回放 seq / 包号）；
- 断续交付会话 `desk_session.py`：按 `/events?after=cursor` 游标重复接入，每页原子落盘；
- 测试 `tests/test_trialdesk.py`（22 项）+ 既有协议测试，共 24 项全部通过；
- `reports/`、`states/` 内有基于 `observations.ndjson` 的现成示例产物。

```bash
python3 -m unittest discover -s tests -v   # 全部核验
python3 analyze.py                          # 当班总览（无参数）
python3 analyze.py demo                     # 重新生成 reports/ 与 states/ 全套示例
```

## 1. 为什么不能按电脑时间拼表

网关/电脑收到桥接消息的时刻（数据中的 `arrived_ms`、回放 `seq` 先后）只表示**交付先后**，
不等于设备采样时刻。采样时刻只能由 “sync（设备计数）+ 同 pulse 的 ground（地面参考时间±双侧误差）”
建立的锚点，结合 `devices.json` 的计数器模数 `tick_mod`、tick 周期 `period_ms`、允许漂移 `ppm`
传播得到。`arrived_ms` 在本工具里只用于独立的“逾期上报”标记（`lateness_ms`），**绝不**参与对时。

## 2. 区间模型（不用中点硬凑）

对 boot `(device, boot)` 的每个锚点 `(u, g±e)`，把目标 tick 按模数提升到最近的未回卷坐标 `x`，
令 `d = x − u`，则该锚点给出的参考时间区间为：

```
[ g−e + d·P·(1−ρ) − q ,  g+e + d·P·(1+ρ) + q ]     d ≥ 0（向后传播）
```

向前/向后用带符号 `d` 的同一式（漂移项为 `|d|·P·ρ`）。其中 `ρ = ppm·1e-6`，
`q` 是可选采样误差（设备表中的 `sample_error_ms` / `*_error_ticks`，缺省 0；
地面双侧误差 `err_ms` 始终计入）。多个锚点分别传播后**取交集**：

- 补来的可靠脉冲 → 多一个锚点 → 交集通常收窄（“收窄既有估计”）；
- 交集为空 → `interval_status=conflict`，说明脉冲不可靠或 boot/开机号标错；
- 没有任何 sync+ground 锚点 → `unanchored`，进入“等待对时材料”清单；
- 计数器回卷由 `tick_mod` 提升处理；重启/新 boot 用 boot 名隔离，**同一个 tick 数字在不同 boot
  （如 W0 的 s2 与 W1 的 reboot/s3 都是 tick 6）是完全不同的时刻**。

每个样本输出闭区间 `interval_ms=[lo,hi]`，并据此给出：

- `possible_phases` / `possible_locations`：区间相交的全部工况（含 `__outside__`）；
- `assured_phase`：整个区间唯一保证落入的工况；跨边界时为 `null` 且 `crosses_boundary=true`。

工况按参考时间 **左闭右开**；`handoff`（如 seq 15 把 slow/loaded 边界 `10225 → 10174`）
按 seq 顺序修订“本次实际分段”。

## 3. 通道配对与多通道峰值

配对误差取 `policy.json` 的 `pair_tolerance_ms`（±35 ms）。对两样本区间 `I_a,I_b`：

- 最近距离 `dmin = max(0, lo_a−hi_b, lo_b−hi_a)`；`dmin ≤ tol` → **possible**（有可能同刻）；
- 最远距离 `dmax = max(|lo_a−hi_b|, |hi_a−lo_b|)`；`dmax ≤ tol` → **assured**（任意误差组合内都对齐）；
- 再要求两端 assured 候选唯一（`unique`），才算 `confident_merge`；
- 双方 `assured_phase` 相同，才允许作出“同段多通道结论”。

因此要区分两类不确定：

- **配对本身不 assured**：如 `wheel/W0#17` 与 `tow/T0#43`，`dmin≈31.96 ≤35` 仅 possible，
  `dmax≈48.04 >35`，**禁止硬合并**；
- **配对 assured 但工况跨边界**：如 return 段 `W1#1/T1#1`、`#5/#5`，通道可对齐，
  但是否落在 `[20000,20200)` 不能保证，工况归属保留 `return` 与段外两种可能。

多通道峰值只有在“各通道 assured 段内最大值样本彼此 assured+唯一配对且 assured 同一工况”时
才写成结论；否则报告明确说明为何不能作联合峰值结论。

## 4. 交验准备、缺样与等待材料

- 实际样本**只来自 batch 的 `values`**；`close {first,last}` 仅为“已交付范围”的声明。
  `close_checks` 列出范围内没有 value 的样本号（基线场景 seq 10 的 W0 close 声称到 #21，
  但当时 batch 只到 #20 —— #21 要等 seq 23 的包 `w-77` 与 seq 24 的 retag 才补齐）。
- 按样本号与 tick 增量检查断号、tick 非单调、超过设备 `gap_ticks` 的突跳，输出连续段 `runs` 与断口。
- 每个工况给出 `status`：`deliverable` / `deliverable_with_holds` / `blocked`，
  以及 `blockers`、`holds`、`awaiting`（明确“等哪一份材料”）。一个工况被缺证据卡住，
  **不影响资料齐全的其他工况交付**；完全无锚点的 boot 只进报告级等待清单，不扩散阻塞无关工况。

基线场景的当前结论（见 `reports/TR-current.md`）：

| 工况 | 实际 assured 样本 | 结论 |
|---|---|---|
| slow `[10000,10174)`（handoff 后） | wheel W0#17,#18；tow T0#43 | 资料**可交验**，但挂 `citation_needs_reverification`：原 TR-9 的 slow 峰值结论需换发；本段可独立交付的联合峰值为 `W0#18=18` / `T0#43=90`（约 10140 ms） |
| loaded `[10174,10600)` | wheel W0#19–#21；tow T0#44–#52 | 可交验；真峰值 `W0#19=24` / `T0#44=150`（区间约 [10176,10184] ms），即 TR-9 那对样本当前应归本段 |
| return `[20000,20200)` | W1/T1 #2–#4（#1、#5 跨边界保留） | 可交验（含边界保留项）；两轮峰值 #4 与 #2 相差约 100 ms，**不能**作联合峰值 |

工况状态分 `deliverable` / `deliverable_with_holds` / `blocked`；其中 slow 的 `deliverable` 布尔值仍为
`true`（资料齐全），`deliverable_with_holds` 表示还带着引用换发或边界保留项。版本比较会额外给出
`phase_readiness` 变化（例如 v1(seq≤14)→v2(全量)：slow 的 “close 缺 #21” 保留项解除、同时新增
“TR-9 待重验”；return 的“无证据”阻塞在 s3 锚点到达后变为 4 条跨边界保留项）。

## 5. 正式引用（issue）：冻结当时依据 + 当前影响复核

每条 `issue`（如 seq 4 `TR-9` 引用 `phase=slow, wheel W0#19, tow T0#44`）输出：

- `basis_frozen_at_citation`：只用 **seq 严格小于 issue** 的 sync/ground 锚点与当时已知工况表
  重建并冻结的依据。TR-9 当时仅有 s1（±8 ms）锚点，#19/#44 区间约
  `[10171.96,10188.05]`，在原边界 10225 下保证属于 slow、可 assured 配对，故当时引用成立。
  同时诚实注明：样本号→tick/值的 batch（seq 5/6）在 issue seq 4 之后才送入回放流。
- 当前复核：s2（seq 7–9）把区间收窄到约 `[10176,10184]`，handoff seq 15 把边界提前到 10174，
  于是 #19/#44 当前**唯一保证属于 loaded** —— `status=affected`、`needs_reverification=true`，
  触发证据 `[7,8,9,15]`。即：峰值与配对是真的，但“slow 工况峰值”这一**工况归属结论被更正**，
  TR-9 必须重新交验/更正；历史记录仍保留当时的依据，不被改写。

retag（seq 24 `w-77: W1→W0`）只移动该包归属：`wheel/W1#21 → wheel/W0#21`（tick 10 按
`P=256` 提升为 266，恰为 W0 #21），输出 `retag_impacts`：新时空区间、可能工况、
需重验片段/工况、是否波及已有 issue（本例未直接命中 TR-9 引用坐标）。

## 6. 当班工作流

### 6.1 直接从同格式场景生成交验记录

```bash
python3 analyze.py report \
  --scene observations.ndjson \
  --out reports/TR-current.json \
  --markdown reports/TR-current.md --summary

# 只看到某 seq 为止的资料（模拟较早的班中版本）
python3 analyze.py report --upto-seq 14 \
  --out reports/TR-v1.json --markdown reports/TR-v1.md
```

`--devices` / `--policy` 可指向另一份设备表/工况表（也可放在子命令后），`--scene` 可换场景。

### 6.2 重复接入 HTTP 回放台，暂停 / 恢复

终端 A：

```bash
python3 bench.py --listen 8765
```

终端 B（可反复执行；状态文件保存游标和全部已收事件，每页原子落盘）：

```bash
# 先取一页就“暂停”（也可直接 Ctrl-C，已落盘的页可恢复）
python3 analyze.py pull --url http://127.0.0.1:8765 \
  --state states/desk.json --limit 8 --max-pages 1

# 暂停期间查看某段准备情况
python3 analyze.py phase slow --state states/desk.json

# 之后恢复：从 cursor=8 继续，幂等不重复
python3 analyze.py pull --url http://127.0.0.1:8765 --state states/desk.json

# 用已收资料出报告
python3 analyze.py report --state states/desk.json \
  --markdown reports/desk.md --out reports/desk.json
```

也可以把另一份 NDJSON 幂等并入同一会话：`analyze.py ingest --scene other.ndjson --state states/desk.json`。

### 6.3 比较前后两版工况记录并定位原始来源

```bash
python3 analyze.py compare reports/TR-v1-upto14.json reports/TR-current.json \
  --out reports/TR-compare.json --markdown reports/TR-compare-v1-v2.md
```

变化类型包括：证据范围、工况时间窗、样本增删/归属、交验状态、联合峰值、可对齐样本对、
引用影响（`upheld→affected`）、retag。每条变化的 `provenance` 都是
`设备/boot#采样号`（必要时附 seq/包号），可直接回原始设备记录查找。

### 6.4 本地网页复核台（可选）

```bash
python3 analyze.py view --port 8770 \
  --compare reports/TR-v1-upto14.json reports/TR-current.json \
  --state states/desk-resumed-full.json
# 浏览器打开 http://127.0.0.1:8770
```

页面为零依赖单页（仅回环侦听）：工况卡片与配对/峰值/等待材料、issue 当时依据与当前复核、
待材料清单、全样本区间与 seq/包号溯源筛选、前后版 diff 表。点击任意蓝色坐标会跳到
“样本溯源”并按该 `设备/boot#采样号` 过滤。网页只展示 `reconcile.py` 的判定，不另算逻辑。

## 7. 作为库使用

```python
import reconcile as R

rows = R.load_rows("observations.ndjson")
devices = R.load_json("devices.json")
policy = R.load_json("policy.json")

report = R.build_report(rows, devices, policy)          # 全量
early  = R.build_report(rows, devices, policy, upto_seq=10)
diff   = R.compare_reports(early, report)

report["sample_index"]["wheel/W0#19"]["interval_ms"]     # [10175.994, 10184.006]
report["phases"]                                          # 各工况准备/峰值/等待材料
report["citations"]                                       # TR-9 冻结依据 + 当前影响
```

## 8. 文件说明

| 文件 | 职责 |
|---|---|
| `bench.py` | 既有本地回环回放台（`/devices`、`/events`、`/commands`），未改其契约 |
| `protocol.md` | 事件字段与现场解释约定 |
| `reconcile.py` | 纯函数引擎：锚点/区间/回卷、工况归属、连续性、配对、峰值、交验状态、引用冻结依据、retag 影响、版本比较 |
| `markdown_report.py` | 中文可复核 Markdown 渲染 |
| `desk_session.py` | 游标增量接入、状态持久化、暂停/恢复 |
| `view_server.py` | 零依赖只读本地复核网页与 JSON API |
| `solution.py` | 公共 API 兼容入口（再导出 `reconcile`） |
| `analyze.py` | 命令行入口（report / phase / pull / ingest / compare / view / demo） |
| `tests/test_trialdesk.py` | 22 项：关键区间数值、收窄、回卷、boot 隔离、缺锚点、断号/tick 突跳、冲突、跨边界、配对层级、TR-9、retag、close、HTTP 续传、版本比较、CLI |
| `reports/` | 示例当前版、seq≤14 旧版、前后比较、HTTP 会话版（JSON+MD） |
| `states/` | 暂停在 cursor=8 与恢复到 24 的会话状态样例 |

### 边界与诚实声明

- 区间是在“给定误差界与 ppm 漂移界均为硬界、漂移线性有界”的工程约定下计算的；
  若现场给出正式的采样误差字段，引擎会自动并入（见 `device_caps` 支持的字段名）。
- 引擎只做资料核对与不确定性保留，不替工程师决定物理峰值；区间不能收窄时，
  输出的是“等哪份材料”和全部可能归属，而不是一个好看的中点。
