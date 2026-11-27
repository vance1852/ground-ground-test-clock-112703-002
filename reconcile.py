"""多设备脉冲/遥测资料的对时、区间归属与工况交验引擎（仅标准库）。

设计原则
--------
1. 每个“设备 + 开机段(boot)”维护独立的局部计数器轴，boot 之间绝不合并，
   同 tick 出现在不同 boot（回卷 / 复位 / 新 boot）含义不同。
2. sync + 同 pulse 的 ground 构成对时锚点：局部 tick ↔ 参考时间闭区间。
   ground 的 ``err_ms`` 是双侧误差，``ppm`` 是允许相对漂移；多个锚点分别
   传播区间后取交集，补来的脉冲因此可以收窄既有估计；交集为空表示证据冲突。
3. 任何样本时刻都以闭区间 ``[lo_ms, hi_ms]`` 表达，工况归属返回“可能工况
   集合”和“唯一可保证工况”，绝不用中点硬凑。
4. 配对分 possible（区间最近距离 ≤ 允许误差）与 assured（区间最远距离仍
   ≤ 误差且候选唯一）两层；只有 assured 配对 + 双方唯一保证属于同一工况，
   才允许作出多通道同段结论。
5. close 只是已交付样本号范围的声明，实际样本只来自 batch 的 values；
   缺值、断号、tick 突跳、逾期到达、retag 更正分别留证。
6. issue 引用按“引用发生时(seq 之前)可见证据”冻结对时与通道依据，同时
   用当前全部证据复核，给出受影响结论与待重验片段。

本模块所有 analyze/build/compare 函数返回 JSON 可序列化的普通 dict/list。
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Iterable

SCHEMA = "trialdesk.report/v1"
OUTSIDE = "__outside__"

# ---------------------------------------------------------------------------
# 读取与通用工具
# ---------------------------------------------------------------------------


def load_json(path: str | Path) -> dict:
    with Path(path).open(encoding="utf-8") as fh:
        return json.load(fh)


def load_rows(path: str | Path) -> list[dict]:
    """读取 observations.ndjson，并保持 seq 即回放/交付顺序。"""
    rows: list[dict] = []
    with Path(path).open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    if [r.get("seq") for r in rows] != list(range(1, len(rows) + 1)):
        raise ValueError("观测 seq 必须从 1 连续排列")
    return rows


def rows_until(rows: Iterable[dict], upto_seq: int | None) -> list[dict]:
    if upto_seq is None:
        return list(rows)
    return [r for r in rows if int(r["seq"]) <= int(upto_seq)]


def r3(value: float | None) -> float | None:
    if value is None:
        return None
    return round(float(value), 3)


def coord(device: str, boot: str, sample: int | str) -> str:
    return f"{device}/{boot}#{sample}"


def prov_from_row(row: dict, **extra: Any) -> dict:
    """构造统一的溯源信息：原始设备、开机段、采样号、回放 seq/包号/refs。"""
    out = {
        "seq": row.get("seq"),
        "device": row.get("device"),
        "kind": row.get("kind"),
    }
    if row.get("boot") is not None:
        out["boot"] = row.get("boot")
    if row.get("packet") is not None:
        out["packet"] = row.get("packet")
    if row.get("first") is not None:
        out["first"] = row.get("first")
    if row.get("refs"):
        out["refs"] = list(row["refs"])
    if row.get("arrived_ms") is not None:
        out["arrived_ms"] = row.get("arrived_ms")
    out.update(extra)
    return out


# ---------------------------------------------------------------------------
# 设备能力
# ---------------------------------------------------------------------------


def device_caps(device_id: str, devices: dict) -> dict:
    raw = devices.get(device_id, {}) or {}
    caps = {
        "tick_mod": raw.get("tick_mod"),
        "period_ms": raw.get("period_ms"),
        "ppm": raw.get("ppm", 0.0) or 0.0,
        "gap_ticks": raw.get("gap_ticks"),
    }
    # “采样误差”在资料里可能以多种等价字段给出；存在才计入，缺省为 0，
    # 不擅自放大区间。ground.err_ms 始终作为双侧参考误差计入。
    quantum = raw.get("sample_error_ms", raw.get("quantum_ms"))
    if quantum is None:
        err_ticks = raw.get(
            "sample_error_ticks",
            raw.get("tick_error_ticks", raw.get("error_ticks", 0)),
        )
        period = caps["period_ms"] or 0
        quantum = float(err_ticks or 0) * float(period)
    caps["sample_error_ms"] = float(quantum or 0.0)
    return caps


# ---------------------------------------------------------------------------
# retag / handoff 等更正与修订
# ---------------------------------------------------------------------------


def build_retag_index(rows: list[dict]) -> dict[str, dict]:
    """packet 键 -> 当前生效的 retag 信息（按 seq 顺序，后标签覆盖）。

    定位被修订包的方式（按协议与现场资料）：``packet`` 包号、``packet_seq``
    显式回放序号、或 ``refs`` 中指向的 batch 行。即使 batch 没有 packet 字符串，
    也能用 ``target_seq`` 把 retag 关联到具体 batch。无包号时用 ``__seq:<n>`` 作键。
    """
    result: dict[str, dict] = {}
    by_seq = {r["seq"]: r for r in rows}
    for row in rows:
        if row.get("kind") != "retag":
            continue
        packet = row.get("packet")
        target_seq = row.get("packet_seq")
        if target_seq is not None:
            target_seq = int(target_seq)
        # refs 兜底：找指向的 batch 包记录。
        if target_seq is None:
            for ref in row.get("refs", []):
                target = by_seq.get(ref)
                if target and target.get("kind") == "batch":
                    target_seq = int(target["seq"])
                    if packet is None and target.get("packet"):
                        packet = target["packet"]
                    break
        # 也允许 packet_seq 已给但 packet 缺失时从目标行补包号。
        if packet is None and target_seq is not None:
            target = by_seq.get(target_seq)
            if target is not None and target.get("packet"):
                packet = target["packet"]
        key = packet if packet is not None else f"__seq:{target_seq}"
        result[key] = {
            "packet": packet,
            "key": key,
            "seq": row["seq"],
            "from_boot": row.get("from_boot"),
            "to_boot": row.get("to_boot"),
            "packet_seq": target_seq,
            "arrived_ms": row.get("arrived_ms"),
            "refs": list(row.get("refs", [])),
            "row": row,
        }
    return result


def retag_for_batch(row: dict, retags: dict[str, dict]) -> dict | None:
    """按包号或 batch 自身回放 seq 找到生效 retag。"""
    if row.get("packet") and row["packet"] in retags:
        return retags[row["packet"]]
    for tag in retags.values():
        if tag.get("packet_seq") is not None and tag["packet_seq"] == row.get("seq"):
            return tag
    return None


def effective_boot_for_batch(row: dict, retags: dict[str, dict]) -> tuple[str, dict | None]:
    """返回 (生效 boot, 生效 retag 证据)。无 retag 时就是行内 boot。"""
    tag = retags.get(row.get("packet")) if row.get("packet") else None
    if tag and tag.get("to_boot"):
        return tag["to_boot"], tag
    return row.get("boot"), None


def apply_handoffs(policy_phases: list[dict], rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """按 seq 顺序应用 handoff，返回 (生效工况表, 应用记录/异常)。"""
    phases = [dict(p) for p in policy_phases]
    applied: list[dict] = []
    by_id = {p["id"]: p for p in phases}
    for row in sorted((r for r in rows if r.get("kind") == "handoff"), key=lambda r: r["seq"]):
        left_id, right_id = row.get("left"), row.get("right")
        rec = {
            "seq": row["seq"],
            "at_ms": row.get("at_ms"),
            "left": left_id,
            "right": right_id,
            "old_end": row.get("old_end"),
            "new_end": row.get("new_end"),
            "refs": list(row.get("refs", [])),
            "old_end_matched": None,
        }
        left = by_id.get(left_id)
        right = by_id.get(right_id)
        if left is None or right is None:
            rec["warning"] = "handoff 指向未知工况"
            applied.append(rec)
            continue
        rec["old_end_matched"] = (left.get("end") == row.get("old_end"))
        left["end"] = row["new_end"]
        right["start"] = row["new_end"]
        rec["effective_boundary"] = row["new_end"]
        applied.append(rec)
    return phases, applied


# ---------------------------------------------------------------------------
# 锚点与区间数学
# ---------------------------------------------------------------------------


def lift_nearest(raw_tick: float, anchor_tick: float, mod: int | None) -> float:
    """把可能已回卷/取模的 raw_tick 提升到离 anchor_tick 最近的模周期坐标。"""
    if not mod:
        return raw_tick
    k = round((anchor_tick - raw_tick) / mod)
    return raw_tick + k * mod


def build_anchors(rows: list[dict]) -> dict[tuple[str, str], list[dict]]:
    """(device, boot) -> 可用锚点列表。

    只有 sync 且同 pulse 存在 ground 记录时才成为“可用锚点”；
    缺 ground 的 sync 记入 dangling，缺 sync 的 ground 不构成设备锚点。
    """
    grounds: dict[str, list[dict]] = {}
    for row in rows:
        if row.get("kind") == "ground":
            grounds.setdefault(row.get("pulse"), []).append(row)

    anchors: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        if row.get("kind") != "sync":
            continue
        key = (row.get("device"), row.get("boot"))
        for g in grounds.get(row.get("pulse"), []):
            anchors.setdefault(key, []).append(
                {
                    "pulse": row.get("pulse"),
                    "u": float(row["tick"]),
                    "g": float(g["at_ms"]),
                    "err": float(g.get("err_ms", 0.0)),
                    "seq_sync": row["seq"],
                    "seq_ground": g["seq"],
                    "refs_sync": list(row.get("refs", [])),
                }
            )
    for key in anchors:
        anchors[key].sort(key=lambda a: (a["g"], a["seq_sync"]))
    return anchors


def dangling_syncs(rows: list[dict]) -> list[dict]:
    ground_pulses = {r.get("pulse") for r in rows if r.get("kind") == "ground"}
    out = []
    for row in rows:
        if row.get("kind") == "sync" and row.get("pulse") not in ground_pulses:
            out.append(
                {
                    "device": row.get("device"),
                    "boot": row.get("boot"),
                    "pulse": row.get("pulse"),
                    "seq": row["seq"],
                    "await": f"pulse {row.get('pulse')} 的 hub/ground 参考时间与双侧误差记录",
                }
            )
    return out


def tick_interval(
    raw_tick: float | None,
    caps: dict,
    anchors: list[dict],
) -> dict:
    """计算一个局部 tick 对应的参考时间闭区间。

    返回 dict：
      status: anchored | unanchored | conflict | no_tick
      interval_ms: [lo, hi] 或 None
      estimates: 每个锚点独立传播的区间（审计/展示“收窄”过程）
    """
    if raw_tick is None:
        return {"status": "no_tick", "interval_ms": None, "estimates": []}
    if not anchors:
        return {"status": "unanchored", "interval_ms": None, "estimates": []}

    period = float(caps.get("period_ms") or 0.0)
    rho = float(caps.get("ppm") or 0.0) * 1e-6
    quantum = float(caps.get("sample_error_ms") or 0.0)
    mod = caps.get("tick_mod")

    estimates: list[dict] = []
    lo = -math.inf
    hi = math.inf
    for a in anchors:
        x = lift_nearest(float(raw_tick), a["u"], mod)
        d = x - a["u"]
        nominal = d * period
        drift = abs(d) * period * rho
        e = a["err"]
        est_lo = a["g"] - e + nominal - drift - quantum
        est_hi = a["g"] + e + nominal + drift + quantum
        estimates.append(
            {
                "pulse": a["pulse"],
                "anchor_seq": a["seq_sync"],
                "coordinate_tick": r3(x),
                "delta_ticks": r3(d),
                "interval_ms": [r3(est_lo), r3(est_hi)],
            }
        )
        lo = max(lo, est_lo)
        hi = min(hi, est_hi)

    if lo > hi + 1e-6:
        return {
            "status": "conflict",
            "interval_ms": None,
            "intersection_raw": [r3(lo), r3(hi)],
            "estimates": estimates,
        }
    return {
        "status": "anchored",
        "interval_ms": [r3(lo), r3(hi)],
        "width_ms": r3(hi - lo),
        "estimates": estimates,
    }


# ---------------------------------------------------------------------------
# 样本台账（应用 retag；保留重复/冲突交付）
# ---------------------------------------------------------------------------


def build_samples(rows: list[dict], retags: dict[str, dict]) -> list[dict]:
    """把 batch 行展开成逐样本记录。同一坐标多次交付会合并 observations。"""
    merged: dict[tuple[str, str, int], dict] = {}
    order: list[tuple[str, str, int]] = []

    for row in rows:
        if row.get("kind") != "batch":
            continue
        device = row["device"]
        tag = retag_for_batch(row, retags)
        eff_boot = tag["to_boot"] if tag and tag.get("to_boot") else row.get("boot")
        first = int(row["first"])
        step = row.get("step_ticks")
        values = row.get("values", [])
        for j, value in enumerate(values):
            n = first + j
            raw_tick = None
            if row.get("tick") is not None and step is not None:
                raw_tick = float(row["tick"]) + j * float(step)
            key = (device, eff_boot, n)
            obs = {
                "value": value,
                "seq": row["seq"],
                "packet": row.get("packet"),
                "raw_tick": raw_tick,
                "step_ticks": step,
                "arrived_ms": row.get("arrived_ms"),
                "refs": list(row.get("refs", [])),
                "retagged": bool(tag),
                "original_boot": tag["from_boot"] if tag else None,
                "retag_seq": tag["seq"] if tag else None,
            }
            if key not in merged:
                merged[key] = {
                    "device": device,
                    "boot": eff_boot,
                    "sample": n,
                    "coordinate": coord(device, eff_boot, n),
                    "observations": [obs],
                }
                order.append(key)
            else:
                merged[key]["observations"].append(obs)

    samples: list[dict] = []
    for key in order:
        item = merged[key]
        obss = item["observations"]
        values = {o["value"] for o in obss}
        ticks = [o["raw_tick"] for o in obss if o["raw_tick"] is not None]
        item["value"] = obss[0]["value"]
        item["conflict"] = len(values) > 1
        item["raw_tick"] = ticks[0] if ticks else None
        # 同一 raw_tick 的不同交付是重复；不同 tick 断言也留冲突标记。
        item["tick_conflict"] = len({round(t, 6) for t in ticks}) > 1
        item["deliveries"] = len(obss)
        item["provenance"] = [
            {
                "seq": o["seq"],
                "packet": o["packet"],
                "arrived_ms": o["arrived_ms"],
                "refs": o["refs"],
                "retagged": o["retagged"],
                "original_boot": o["original_boot"],
                "retag_seq": o["retag_seq"],
            }
            for o in obss
        ]
        samples.append(item)
    samples.sort(key=lambda s: (s["device"], s["boot"], s["sample"]))
    return samples


def build_close_declarations(rows: list[dict], retags: dict[str, dict]) -> list[dict]:
    out = []
    for row in rows:
        if row.get("kind") != "close":
            continue
        # close 按 (device, boot) 声明；若其 refs 指向被 retag 的包，boot
        # 仍以 close 行自身为准（声明本身没有被 retag 修订）。
        out.append(
            {
                "device": row["device"],
                "boot": row["boot"],
                "first": int(row["first"]),
                "last": int(row["last"]),
                "seq": row["seq"],
                "refs": list(row.get("refs", [])),
            }
        )
    return out


# ---------------------------------------------------------------------------
# 工况区间归属
# ---------------------------------------------------------------------------


def locate_in_phases(interval: list[float] | None, phases: list[dict]) -> dict:
    empty = {
        "status": "unlocalized", "possible_phases": [], "possible_locations": [],
        "assured_phase": None, "crosses_boundary": False,
    }
    if interval is None:
        return empty
    lo, hi = interval
    possible: list[str] = []
    fully_inside: list[str] = []
    eps = 1e-9
    for p in phases:
        s, e = float(p["start"]), float(p["end"])
        # 工况 [s,e) 左闭右开；不确定区间 [lo,hi] 为闭区间。
        # 可能相交：lo < e（右端开）且 hi >= s（左端闭，hi==s 时 s 仍可取）。
        if lo < e and hi >= s - eps:
            possible.append(p["id"])
        # 保证属于：lo>=s，且 hi 严格不到右端 e（hi==e 时 e 已不属于本工况）。
        if lo + eps >= s and hi < e + eps and not (abs(hi - e) <= eps and hi >= e):
            fully_inside.append(p["id"])
    outside = interval_has_outside(lo, hi, phases)
    possible_locations = possible + ([OUTSIDE] if outside else [])
    assured = fully_inside[0] if len(fully_inside) == 1 and not outside else None
    crosses = len(possible_locations) > 1
    return {
        "status": "assured" if assured else ("boundary" if crosses else "partial"),
        "possible_phases": possible,
        "possible_locations": possible_locations,
        "assured_phase": assured,
        "crosses_boundary": crosses,
    }


def interval_has_outside(lo: float, hi: float, phases: list[dict]) -> bool:
    """闭区间 [lo,hi] 中是否存在不被任何半开工况 [s,e) 覆盖的时刻。"""
    if not phases:
        return True
    eps = 1e-9
    cur = lo
    for p in sorted(phases, key=lambda x: x["start"]):
        s, e = float(p["start"]), float(p["end"])
        if e <= cur:
            continue
        if s > cur + eps:
            return True  # cur .. s 之间是工况空隙
        cur = max(cur, e)
        if cur > hi + eps:
            return False  # 工况右端严格越过 hi，hi 落在工况内部
        # cur≈hi 时 hi 是该工况右端点（右开，不被本工况包含）；
        # 若存在从 cur=hi 开始的下一工况，下一轮会把 hi 作为左端点覆盖。
    return True


# ---------------------------------------------------------------------------
# 连续性 / 缺样核对
# ---------------------------------------------------------------------------


def continuity_for_boot(
    device: str,
    boot: str,
    boot_samples: list[dict],
    caps: dict,
    anchors: list[dict],
) -> dict:
    """对一个 (device, boot) 的实际样本做断号与 tick 突跳检查。"""
    ordered = sorted(boot_samples, key=lambda s: s["sample"])
    gaps: list[dict] = []
    runs: list[dict] = []
    if not ordered:
        return {"runs": [], "gaps": [], "actual_range": None}

    run_start = ordered[0]["sample"]
    run_prev = ordered[0]["sample"]

    def close_run(end_sample: int) -> None:
        runs.append({"first": run_start, "last": end_sample, "count": end_sample - run_start + 1})

    canonical: dict[int, float | None] = {}
    for s in ordered:
        if s.get("raw_tick") is None:
            canonical[s["sample"]] = None
        elif anchors:
            a0 = anchors[0]
            canonical[s["sample"]] = lift_nearest(float(s["raw_tick"]), a0["u"], caps.get("tick_mod"))
        else:
            canonical[s["sample"]] = float(s["raw_tick"])

    gap_limit = caps.get("gap_ticks")
    for prev, cur in zip(ordered, ordered[1:]):
        n0, n1 = prev["sample"], cur["sample"]
        reasons = []
        missing_numbers = list(range(n0 + 1, n1)) if n1 > n0 + 1 else []
        if missing_numbers:
            reasons.append("sample_number_jump")
        t0, t1 = canonical.get(n0), canonical.get(n1)
        delta_ticks = None
        if t0 is not None and t1 is not None:
            delta_ticks = t1 - t0
            if delta_ticks <= 0:
                reasons.append("tick_non_monotonic")
            elif gap_limit is not None and delta_ticks > float(gap_limit):
                reasons.append("tick_gap_over_limit")
        if reasons:
            close_run(run_prev)
            gaps.append(
                {
                    "after_sample": n0,
                    "before_sample": n1,
                    "missing_numbers": missing_numbers,
                    "delta_ticks": r3(delta_ticks),
                    "gap_ticks_limit": gap_limit,
                    "reasons": reasons,
                    "after_coordinate": coord(device, boot, n0),
                    "before_coordinate": coord(device, boot, n1),
                }
            )
            run_start = n1
        run_prev = n1
    close_run(ordered[-1]["sample"])
    return {
        "runs": runs,
        "gaps": gaps,
        "actual_range": {"first": ordered[0]["sample"], "last": ordered[-1]["sample"]},
    }


# ---------------------------------------------------------------------------
# 配对
# ---------------------------------------------------------------------------


def pair_relation(a: dict, b: dict, tolerance_ms: float) -> dict | None:
    ia, ib = a.get("interval_ms"), b.get("interval_ms")
    if not ia or not ib:
        return None
    alo, ahi = ia
    blo, bhi = ib
    dmin = max(0.0, alo - bhi, blo - ahi)
    dmax = max(abs(alo - bhi), abs(ahi - blo))
    center_delta = abs(((alo + ahi) / 2) - ((blo + bhi) / 2))
    possible = dmin <= tolerance_ms + 1e-9
    assured = dmax <= tolerance_ms + 1e-9
    return {
        "a": a["coordinate"],
        "b": b["coordinate"],
        "min_distance_ms": r3(dmin),
        "max_distance_ms": r3(dmax),
        "center_delta_ms": r3(center_delta),
        "possible": possible,
        "assured": assured,
        "tolerance_ms": tolerance_ms,
    }


def build_pairs(sample_view: list[dict], required: list[str], tolerance_ms: float) -> list[dict]:
    by_device = {d: [s for s in sample_view if s["device"] == d] for d in required}
    pairs: list[dict] = []
    if len(required) < 2:
        return pairs
    primary, secondary = required[0], required[1]
    for a in by_device.get(primary, []):
        for b in by_device.get(secondary, []):
            rel = pair_relation(a, b, tolerance_ms)
            if rel and rel["possible"]:
                rel = dict(rel)
                rel["a_phases"] = a.get("possible_phases", [])
                rel["b_phases"] = b.get("possible_phases", [])
                rel["a_assured_phase"] = a.get("assured_phase")
                rel["b_assured_phase"] = b.get("assured_phase")
                rel["same_phase_assured"] = (
                    rel["assured"]
                    and a.get("assured_phase") is not None
                    and a.get("assured_phase") == b.get("assured_phase")
                )
                common = set(a.get("possible_phases", [])) & set(b.get("possible_phases", []))
                rel["common_possible_phases"] = sorted(common)
                pairs.append(rel)
    # 唯一性标注：每个样本最多一个 assured 对端才算“有把握合并”。
    assured_count: dict[str, int] = {}
    for p in pairs:
        if p["assured"]:
            assured_count[p["a"]] = assured_count.get(p["a"], 0) + 1
            assured_count[p["b"]] = assured_count.get(p["b"], 0) + 1
    for p in pairs:
        if p["assured"]:
            p["unique"] = assured_count[p["a"]] == 1 and assured_count[p["b"]] == 1
            p["confident_merge"] = bool(p.get("same_phase_assured") and p["unique"])
        else:
            p["unique"] = False
            p["confident_merge"] = False
    pairs.sort(key=lambda p: (p["min_distance_ms"] if p["min_distance_ms"] is not None else 0))
    return pairs


# ---------------------------------------------------------------------------
# 主报告
# ---------------------------------------------------------------------------


def analyze_scene(
    rows: list[dict],
    devices: dict,
    policy: dict,
    *,
    upto_seq: int | None = None,
    include_citations: bool = True,
    basis_lookup: dict | None = None,
) -> dict:
    """对给定（可截断的）观测全集生成完整核对报告。纯函数。"""
    rows = rows_until(rows, upto_seq)
    max_seq = max((r["seq"] for r in rows), default=0)
    tolerance = float(policy.get("pair_tolerance_ms", 35))
    required = list(policy.get("required", []))

    retags = build_retag_index(rows)
    phases, handoffs = apply_handoffs(policy.get("phases", []), rows)
    anchors = build_anchors(rows)
    dangling = dangling_syncs(rows)
    raw_samples = build_samples(rows, retags)
    closes = build_close_declarations(rows, retags)

    # 为每个样本计算区间与工况归属。
    sample_view: list[dict] = []
    for s in raw_samples:
        caps = device_caps(s["device"], devices)
        key = (s["device"], s["boot"])
        iv = tick_interval(s.get("raw_tick"), caps, anchors.get(key, []))
        view = dict(s)
        view["interval_status"] = iv["status"]
        view["interval_ms"] = iv.get("interval_ms")
        if iv.get("interval_ms"):
            view["mid_ms"] = r3(sum(iv["interval_ms"]) / 2)  # 仅展示；归属判定绝不使用
        else:
            view["mid_ms"] = None
        view["interval_audit"] = iv.get("estimates")
        view["interval_conflict"] = iv["status"] == "conflict"
        loc = locate_in_phases(iv.get("interval_ms"), phases) if iv.get("interval_ms") else {
            "status": iv["status"],
            "possible_phases": [],
            "possible_locations": [],
            "assured_phase": None,
            "crosses_boundary": False,
        }
        view.update(loc)
        # 交付先后/逾期是独立证据：arrived_ms（网关收到时刻）只用于评估延迟，
        # 绝不参与采样时刻区间。lateness = 到达时刻 - 采样区间上界。
        arrivals = [o.get("arrived_ms") for o in s.get("observations", [])
                    if o.get("arrived_ms") is not None]
        if arrivals:
            view["arrived_ms"] = max(arrivals)
            if iv.get("interval_ms"):
                view["lateness_ms"] = r3(max(arrivals) - iv["interval_ms"][1])
            else:
                view["lateness_ms"] = None
        else:
            view["arrived_ms"] = None
            view["lateness_ms"] = None
        sample_view.append(view)

    index: dict[str, dict] = {s["coordinate"]: s for s in sample_view}
    nested: dict[str, dict] = {}
    for s in sample_view:
        nested.setdefault(s["device"], {}).setdefault(s["boot"], {})[str(s["sample"])] = s

    # 连续性（按 device/boot）。
    continuity: dict[str, dict] = {}
    for (device, boot), boot_samples in _group_boot(sample_view):
        caps = device_caps(device, devices)
        continuity[f"{device}/{boot}"] = continuity_for_boot(
            device, boot, boot_samples, caps, anchors.get((device, boot), [])
        )

    # close 声明核对：范围内哪些样本号没有实际 value。
    close_checks = _check_closes(closes, sample_view)

    pairs = build_pairs(sample_view, required, tolerance)

    # retag 影响面与引用复核先算，便于把“正式引用需重验”挂到对应工况。
    retag_impacts = _build_retag_impacts(rows, retags, sample_view, phases)
    citations: list[dict] = []
    if include_citations:
        citations = _build_citations(
            rows, sample_view, index, phases, pairs, tolerance,
            basis_lookup or {}, retags, anchors,
        )

    phases_report = _build_phase_reports(
        phases, required, sample_view, pairs, close_checks, continuity, devices, anchors, dangling
    )
    _attach_citation_holds(phases_report, citations)

    waiting = _collect_waiting(phases_report, citations, retag_impacts, dangling, sample_view)

    clocks = _clock_summary(devices, anchors, rows)

    return {
        "schema": SCHEMA,
        "evidence": {
            "upto_seq": max_seq if upto_seq is None else upto_seq,
            "rows_considered": len(rows),
            "max_seq": max_seq,
            "retags_applied": [t["seq"] for t in retags.values()],
            "handoffs_applied": [h["seq"] for h in handoffs],
        },
        "policy": {
            "reference_unit": policy.get("reference_unit", "ms"),
            "pair_tolerance_ms": tolerance,
            "required": required,
        },
        "schedule": {"phases": phases, "handoffs": handoffs},
        "clocks": clocks,
        "samples": _json_safe(sample_view),
        "sample_index": {c: _thin_sample(s) for c, s in index.items()},
        "continuity": continuity,
        "close_checks": close_checks,
        "pairs": pairs,
        "phases": phases_report,
        "phase_reports": phases_report,  # 别名，便于发现
        "retag_impacts": retag_impacts,
        "citations": citations,
        "issues": citations,  # 别名
        "waiting": waiting,
        "verdicts": {p["id"]: p["status"] for p in phases_report},
    }


def _group_boot(sample_view: list[dict]) -> list[tuple[tuple[str, str], list[dict]]]:
    groups: dict[tuple[str, str], list[dict]] = {}
    for s in sample_view:
        groups.setdefault((s["device"], s["boot"]), []).append(s)
    return list(groups.items())


def _thin_sample(s: dict) -> dict:
    return {
        "coordinate": s["coordinate"],
        "device": s["device"],
        "boot": s["boot"],
        "sample": s["sample"],
        "value": s.get("value"),
        "conflict": s.get("conflict"),
        "interval_ms": s.get("interval_ms"),
        "mid_ms": s.get("mid_ms"),
        "interval_status": s.get("interval_status"),
        "assured_phase": s.get("assured_phase"),
        "possible_phases": s.get("possible_phases", []),
        "possible_locations": s.get("possible_locations", []),
        "crosses_boundary": s.get("crosses_boundary", False),
        "arrived_ms": s.get("arrived_ms"),
        "lateness_ms": s.get("lateness_ms"),
        "provenance": s.get("provenance", []),
    }


def _clock_summary(devices: dict, anchors: dict, rows: list[dict]) -> dict:
    out: dict[str, dict] = {}
    boots_seen = {(r.get("device"), r.get("boot")) for r in rows if r.get("boot") is not None}
    for key in sorted(k for k in boots_seen if k[0] is not None):
        device, boot = key
        caps = device_caps(device, devices)
        aa = anchors.get(key, [])
        reboots = [
            {"seq": r["seq"], "tick": r.get("tick")}
            for r in rows
            if r.get("kind") == "reboot" and r.get("device") == device and r.get("boot") == boot
        ]
        out[f"{device}/{boot}"] = {
            "coordinate": f"{device}/{boot}",
            "device": device,
            "boot": boot,
            "caps": caps,
            "anchor_count": len(aa),
            "anchors": [
                {
                    "pulse": a["pulse"],
                    "local_tick": a["u"],
                    "reference_ms": a["g"],
                    "err_ms": a["err"],
                    "seq_sync": a["seq_sync"],
                    "seq_ground": a["seq_ground"],
                }
                for a in aa
            ],
            "reboot_declarations": reboots,
            "timeable": bool(aa),
        }
    return out


def _check_closes(closes: list[dict], sample_view: list[dict]) -> list[dict]:
    have: dict[tuple[str, str], set[int]] = {}
    for s in sample_view:
        have.setdefault((s["device"], s["boot"]), set()).add(int(s["sample"]))
    report = []
    for c in closes:
        owned = have.get((c["device"], c["boot"]), set())
        missing = [n for n in range(c["first"], c["last"] + 1) if n not in owned]
        extra = sorted(n for n in owned if c["first"] <= n <= c["last"])
        report.append(
            {
                **{k: c[k] for k in ("device", "boot", "first", "last", "seq", "refs")},
                "delivered_in_range": extra,
                "missing_sample_numbers": missing,
                "complete": not missing,
                "await": (
                    [
                        f"{c['device']}/{c['boot']} 样本 {n} 的 batch 数值"
                        for n in missing
                    ]
                    if missing
                    else []
                ),
            }
        )
    return report


def _build_phase_reports(
    phases: list[dict],
    required: list[str],
    sample_view: list[dict],
    pairs: list[dict],
    close_checks: list[dict],
    continuity: dict,
    devices: dict,
    anchors: dict,
    dangling: list[dict],
) -> list[dict]:
    reports: list[dict] = []
    for p in phases:
        pid = p["id"]
        assured = [s for s in sample_view if s.get("assured_phase") == pid]
        possible_only = [
            s
            for s in sample_view
            if pid in s.get("possible_phases", []) and s.get("assured_phase") != pid
        ]
        per_device: dict[str, dict] = {}
        blockers: list[dict] = []
        holds: list[dict] = []

        for d in required:
            ds = sorted((s for s in assured if s["device"] == d), key=lambda s: s["sample"])
            bp = sorted((s for s in possible_only if s["device"] == d), key=lambda s: s["sample"])
            boots = sorted({s["boot"] for s in ds + bp})
            cont = [continuity.get(f"{d}/{b}") for b in boots]
            cont = [c for c in cont if c]
            interior_gaps = []
            for c in cont:
                for g in c.get("gaps", []):
                    # 只把两端都落在本工况保证集合里的断号视为工况内断采。
                    if g["after_coordinate"] in {x["coordinate"] for x in ds} and \
                       g["before_coordinate"] in {x["coordinate"] for x in ds}:
                        interior_gaps.append(g)
            missing_close = [
                cc for cc in close_checks
                if cc["device"] == d
                and _close_touches_phase_boot(cc, ds + bp)
                and cc["missing_sample_numbers"]
            ]
            per_device[d] = {
                "boots": boots,
                "assured_samples": [_thin_sample(s) for s in ds],
                "boundary_or_uncertain_samples": [_thin_sample(s) for s in bp],
                "count_assured": len(ds),
                "continuity": cont,
                "interior_gaps": interior_gaps,
                "missing_declared": [
                    {"close_seq": cc["seq"], "boot": cc["boot"],
                     "missing_sample_numbers": cc["missing_sample_numbers"],
                     "await": cc["await"]}
                    for cc in missing_close
                ],
            }
            if not ds:
                # 只看与本工况有区间交集（跨边界）的样本；完全不可定位的
                # boot 不扩散阻塞到无关工况，而进入报告级 waiting 清单。
                if bp:
                    blockers.append({
                        "code": "no_assured_sample_in_phase",
                        "device": d, "phase": pid,
                        "message": f"{d} 在工况 {pid} 内只有跨边界/不确定样本，不能保证采到本段核心",
                        "coordinates": [s["coordinate"] for s in bp],
                        "await": ["边界附近 err_ms 更小的 ground 记录或新增 sync 锚点以收窄区间"],
                    })
                else:
                    blockers.append({
                        "code": "no_channel_evidence",
                        "device": d, "phase": pid,
                        "message": f"{d} 在工况 {pid} 没有任何可定位且保证在段内的实际 batch 样本",
                        "await": [f"{d} 在 {pid} 时段的 batch 数值、close 交付或对应对时锚点"],
                    })
            for g in interior_gaps:
                holds.append({
                    "code": "acquisition_gap",
                    "device": d, "phase": pid,
                    "message": f"{g['after_coordinate']} 与 {g['before_coordinate']} 之间存在断采 {g['reasons']}",
                    "coordinates": [g["after_coordinate"], g["before_coordinate"]],
                    "missing_numbers": g["missing_numbers"],
                    "await": ["补传缺失 sample 号的 batch；若物理上确未采样，则在工况记录中注明断采区间"],
                })
            for cc in missing_close:
                holds.append({
                    "code": "close_without_values",
                    "device": d, "phase": pid,
                    "message": f"close(seq {cc['seq']}) 声明 {cc['boot']}#{cc['first']}..{cc['last']} 已交付，但缺少数值样本 {cc['missing_sample_numbers']}",
                    "await": cc["await"] or ["对应 batch/包的补传"],
                })

            # 证据/值冲突只作用于实际触及本工况的样本，避免污染无关工况。
            touch = ds + bp
            for s in touch:
                if s.get("interval_conflict"):
                    blockers.append({
                        "code": "anchor_conflict",
                        "device": d, "phase": pid,
                        "message": f"{s['coordinate']} 的多锚点区间交集为空，可能 boot 标错或脉冲不可靠",
                        "coordinates": [s["coordinate"]],
                        "await": ["可靠的新增同步脉冲，或 retag/开机号更正"],
                    })
                if s.get("conflict"):
                    blockers.append({
                        "code": "value_conflict",
                        "device": d, "phase": pid,
                        "message": f"{s['coordinate']} 多次交付的值不一致",
                        "coordinates": [s["coordinate"]],
                        "await": ["对冲突值的裁定或重传 batch"],
                    })

        # 跨边界样本 hold（去重）。
        for s in assured + possible_only:
            if s.get("crosses_boundary") and pid in s.get("possible_phases", []):
                holds.append({
                    "code": "boundary_interval",
                    "device": s["device"], "phase": pid,
                    "message": f"{s['coordinate']} 时间区间 {s['interval_ms']} 跨越工况边界，可能工况={s.get('possible_locations')}",
                    "coordinates": [s["coordinate"]],
                    "interval_ms": s["interval_ms"],
                    "await": ["边界附近误差更小的 ground 或新的 sync 锚点；在收窄前保留全部可能工况"],
                })

        phase_pairs = [pp for pp in pairs if pid in pp.get("common_possible_phases", [])]
        confident_pairs = [pp for pp in phase_pairs if pp.get("confident_merge")
                           and pp.get("a_assured_phase") == pid]
        confident_keys = {(pp["a"], pp["b"]) for pp in confident_pairs}
        # 配对几何上可保证，但至少一个样本的工况归属不保证（跨边界）。
        phase_uncertain_pairs = [
            pp for pp in phase_pairs
            if (pp["a"], pp["b"]) not in confident_keys
            and pp.get("assured") and pp.get("unique")
        ]
        # 配对本身只在区间最近距离意义上 possible，不能当作确定同刻合并。
        weak_pairs = [pp for pp in phase_pairs if not pp.get("assured")]
        possible_pairs = [pp for pp in phase_pairs if not pp.get("confident_merge")]

        if required and len(required) >= 2 and not confident_pairs:
            blockers.append({
                "code": "no_confident_cross_channel_pair",
                "phase": pid,
                "message": f"工况 {pid} 内没有在 ±{pairs[0]['tolerance_ms'] if pairs else '?'}ms 内可唯一保证对齐、且双方都保证属于本工况的通道样本对",
                "await": ["收窄对时区间的同步脉冲，或核对窗口/允许误差与工况边界"],
            })

        peaks = _phase_peaks(pid, required, assured, confident_pairs, possible_only, pairs)

        # 去重 holds/blockers（按 code+message）。
        blockers = _dedup_dicts(blockers)
        holds = _dedup_dicts(holds)
        core_blockers = [b for b in blockers if b["code"] in {
            "no_channel_evidence", "samples_unlocalized", "no_assured_sample_in_phase",
            "no_confident_cross_channel_pair", "anchor_conflict", "value_conflict"}]
        status = "blocked" if core_blockers else ("deliverable_with_holds" if holds else "deliverable")
        report = {
            "id": pid,
            "start": p["start"],
            "end": p["end"],
            "status": status,
            "deliverable": not core_blockers,
            "joint_peak_verifiable": bool(peaks.get("joint_peak")),
            "devices": per_device,
            "confident_pairs": confident_pairs,
            "phase_uncertain_pairs": phase_uncertain_pairs,
            "weak_pairs": weak_pairs,
            "possible_pairs": possible_pairs,
            "peaks": peaks,
            "blockers": blockers,
            "holds": holds,
            "awaiting": _await_list(blockers + holds),
        }
        reports.append(report)
    return reports


def _close_touches_phase_boot(close_check: dict, samples: list[dict]) -> bool:
    return any(s["device"] == close_check["device"] and s["boot"] == close_check["boot"]
               for s in samples)


def _phase_peaks(pid, required, assured, confident_pairs, possible_only, all_pairs) -> dict:
    peaks: dict[str, dict | None] = {}
    for d in required:
        ds = [s for s in assured if s["device"] == d and isinstance(s.get("value"), (int, float))]
        if not ds:
            peaks[d] = None
            continue
        top = max(s["value"] for s in ds)
        winners = [s["coordinate"] for s in ds if s["value"] == top]
        # 若把“仅可能属于本工况”的样本也算进来，最大值是否会改变？
        boundary = [s for s in possible_only if s["device"] == d
                    and isinstance(s.get("value"), (int, float))]
        boundary_higher = [
            {"coordinate": s["coordinate"], "value": s["value"],
             "interval_ms": s.get("interval_ms"),
             "possible_phases": s.get("possible_phases")}
            for s in boundary if s["value"] > top
        ]
        peaks[d] = {
            "value": top,
            "coordinates": winners,
            "assured_phase": pid,
            "boundary_samples_with_higher_value": boundary_higher,
            "peak_is_stable": not boundary_higher,
        }

    joint = None
    if len(required) >= 2:
        p0, p1 = required[0], required[1]
        if peaks.get(p0) and peaks.get(p1):
            w0 = set(peaks[p0]["coordinates"])
            w1 = set(peaks[p1]["coordinates"])
            for pair in confident_pairs:
                if pair["a"] in w0 and pair["b"] in w1:
                    joint = {
                        "phase": pid,
                        "values": {p0: peaks[p0]["value"], p1: peaks[p1]["value"]},
                        "coordinates": {p0: pair["a"], p1: pair["b"]},
                        "pair": pair,
                        "conclusion": (
                            f"在工况 {pid} 内，{pair['a']}={peaks[p0]['value']} 与 "
                            f"{pair['b']}={peaks[p1]['value']} 为允许误差 "
                            f"±{pair['tolerance_ms']}ms 内唯一可保证对齐的同段联合峰值"
                        ),
                        "provenance": [pair["a"], pair["b"]],
                    }
                    break
    aligned_max = None
    if confident_pairs:
        def pair_score(pp):
            return (pp.get("max_distance_ms") or 0)
        best = min(confident_pairs, key=pair_score)
        aligned_max = best
    return {
        "per_device": peaks,
        "joint_peak": joint,
        "strongest_confident_pair": aligned_max,
        "note": None if joint else "各通道峰值样本未在允许误差内 assured 配对，不能作出多通道同段峰值结论",
    }


def _attach_citation_holds(phases_report: list[dict], citations: list[dict]) -> None:
    """把正式引用的复核结果挂到其引用工况上（就地更新状态/awaiting）。

    工况自身资料齐全时仍可交付，但被正式引用过的结论若受新证据影响，
    必须在该工况的准备情况中显式保留“引用待重验”项。
    """
    by_phase = {p["id"]: p for p in phases_report}
    for cit in citations:
        pid = cit.get("cited_phase")
        pr = by_phase.get(pid)
        if pr is None:
            continue
        pr.setdefault("citation_refs", []).append({
            "draft": cit.get("draft"),
            "issue_seq": cit.get("issue_seq"),
            "status": cit.get("status"),
            "needs_reverification": cit.get("needs_reverification"),
        })
        if cit.get("status") == "affected":
            draft = cit.get("draft")
            pr["holds"].append({
                "code": "citation_needs_reverification",
                "phase": pid,
                "message": f"正式引用 {draft}(issue seq {cit.get('issue_seq')}) 的结论受新证据影响："
                           f"{cit.get('impact_summary_zh')}",
                "coordinates": cit.get("provenance", []),
                "await": [f"重新核定并换发/更正 {draft}；原 issue seq {cit.get('issue_seq')} "
                          "的引用时依据已冻结保留，不得直接改写历史记录"],
            })
            if pr["status"] == "deliverable":
                pr["status"] = "deliverable_with_holds"
            pr["deliverable"] = pr["status"] != "blocked"
            pr["awaiting"] = _await_list(pr["blockers"] + pr["holds"])


def _await_list(items: list[dict]) -> list[str]:
    out: list[str] = []
    for it in items:
        for a in it.get("await", []) or []:
            if a not in out:
                out.append(a)
    return out


def _dedup_dicts(items: list[dict]) -> list[dict]:
    seen = set()
    out = []
    for it in items:
        key = it.get("code", "") + "|" + it.get("message", "")
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out


def _collect_waiting(phase_reports, citations, retag_impacts, dangling, sample_view=None) -> list[dict]:
    """汇总“还等什么材料”。保留工况/坐标粒度，相同材料指引不重复列字符串。"""
    out: list[dict] = []
    seen: set[str] = set()

    def add(entry: dict) -> None:
        key = entry.get("material", "") + "|" + str(entry.get("coordinates"))
        if key in seen:
            return
        seen.add(key)
        out.append(entry)

    for pr in phase_reports:
        for b in pr.get("blockers", []):
            for a in b.get("await", []) or []:
                add({"phase": pr["id"], "severity": "blocker", "code": b.get("code"),
                     "material": a, "coordinates": b.get("coordinates", [])})
        for h in pr.get("holds", []):
            for a in h.get("await", []) or []:
                add({"phase": pr["id"], "severity": "hold", "code": h.get("code"),
                     "material": a, "coordinates": h.get("coordinates", [])})
    for d in dangling:
        add({"phase": None, "severity": "blocker", "code": "sync_without_ground",
             "material": d["await"], "coordinates": [f"{d['device']}/{d['boot']}#{d['pulse']}"]})

    # 完全没有锚点的 boot：作为独立片段等待对时材料，不阻塞无关工况。
    if sample_view:
        unanchored_boots: dict[tuple[str, str], list[str]] = {}
        for s in sample_view:
            if s.get("interval_status") == "unanchored":
                unanchored_boots.setdefault((s["device"], s["boot"]), []).append(s["coordinate"])
        for (d, b), coords in sorted(unanchored_boots.items()):
            add({"phase": None, "severity": "blocker", "code": "boot_unanchored",
                 "material": f"{d}/{b} 整段缺少 sync+ground 对时证据，需补同步脉冲/参考时间",
                 "coordinates": coords})
        for s in sample_view:
            if s.get("interval_status") == "no_tick":
                add({"phase": None, "severity": "hold", "code": "sample_without_tick",
                     "material": f"{s['coordinate']} 缺少 tick/step_ticks，无法对时",
                     "coordinates": [s["coordinate"]]})
    return out


# ---------------------------------------------------------------------------
# retag 影响
# ---------------------------------------------------------------------------


def _build_retag_impacts(rows, retags, sample_view, phases) -> list[dict]:
    index = {s["coordinate"]: s for s in sample_view}
    impacts = []
    issues = [r for r in rows if r.get("kind") == "issue"]
    for tag in retags.values():
        row = tag["row"]
        target = _find_retag_target(rows, tag.get("packet"), tag.get("packet_seq"))
        packet_seq = target["seq"] if target else tag.get("packet_seq")
        first = target.get("first") if target else None
        device = target["device"] if target is not None else row["device"]
        old_coord = coord(device, tag["from_boot"], first) if first is not None else None
        new_coord = coord(device, tag["to_boot"], first) if first is not None else None
        new_s = index.get(new_coord) if new_coord else None
        old_s = index.get(old_coord) if old_coord else None
        phases_touched = sorted((new_s or {}).get("possible_phases", []))
        cited: list[str] = []
        for iss in issues:
            srcs = iss.get("sources", {})
            for d, ref in srcs.items():
                c = coord(d, ref.get("boot"), ref.get("sample"))
                if c in (old_coord, new_coord) or tag["packet"] in json.dumps(iss):
                    cited.append(iss.get("draft", f"seq{iss['seq']}"))
        impacts.append({
            "seq": tag["seq"],
            "packet": tag.get("packet") or (target.get("packet") if target else None),
            "packet_seq": packet_seq,
            "device": device,
            "from_boot": tag["from_boot"],
            "to_boot": tag["to_boot"],
            "coordinate_before": old_coord,
            "coordinate_after": new_coord,
            "new_interval_ms": (new_s or {}).get("interval_ms"),
            "new_possible_phases": (new_s or {}).get("possible_phases", []),
            "old_coordinate_present_after_correction": old_s is not None and old_s.get("boot") == tag["to_boot"],
            "phases_to_reverify": phases_touched,
            "fragments_to_reverify": [c for c in (old_coord, new_coord) if c],
            "citations_affected": sorted(set(cited)),
            "message": (
                f"包 {tag['packet']} 开机号由 {tag['from_boot']} 更正为 {tag['to_boot']}："
                f"片段 {old_coord} 移至 {new_coord}，相关工况 {phases_touched or '待对时'} 需重新交验"
            ),
        })
    return impacts


# ---------------------------------------------------------------------------
# issue / 引用复核
# ---------------------------------------------------------------------------


def build_citation_basis(
    rows: list[dict], devices: dict, policy: dict, issue_row: dict
) -> dict:
    """冻结“引用当时”的对时与通道依据。

    - 对时锚点只取 seq 严格小于 issue 的 sync/ground（当时已送达的证据）；
    - 工况表只应用 seq 严格小于 issue 的 handoff（即引用时约定的分段）；
    - 被引用坐标的 tick/值映射取自**原始标签**台账（不应用后来的 retag），
      并单独注明该 batch 映射在回放流中是否晚于 issue 才送达。这样既保留
      当时据以判断的几何依据，也不掩盖资料交付的先后。
    """
    issue_seq = int(issue_row["seq"])
    pre_rows = rows_until(rows, issue_seq - 1)
    tolerance = float(policy.get("pair_tolerance_ms", 35))

    anchors_pre = build_anchors(pre_rows)
    phases_pre, handoffs_pre = apply_handoffs(policy.get("phases", []), pre_rows)
    raw_index = {s["coordinate"]: s for s in build_samples(rows, {})}

    srcs = issue_row.get("sources", {})
    cited_phase = issue_row.get("phase")
    basis_sources: dict[str, dict | None] = {}
    source_intervals: dict[str, dict] = {}
    notes: list[str] = []

    for d, ref in srcs.items():
        boot, n = ref.get("boot"), ref.get("sample")
        c = coord(d, boot, n)
        raw_s = raw_index.get(c)
        if raw_s is None or raw_s.get("raw_tick") is None:
            basis_sources[d] = {
                "coordinate": c,
                "present": False,
                "note": "引用当时及全部资料中都没有把该样本号映射到 tick 的 batch",
            }
            notes.append(f"{c} 缺少样本号→tick 的 batch 映射，引用的对时坐标不完整")
            continue
        caps = device_caps(d, devices)
        iv = tick_interval(raw_s["raw_tick"], caps, anchors_pre.get((d, boot), []))
        loc = locate_in_phases(iv.get("interval_ms"), phases_pre) if iv.get("interval_ms") else {
            "assured_phase": None, "possible_phases": [], "possible_locations": [],
            "crosses_boundary": False, "status": iv["status"],
        }
        mapping_seqs = [o["seq"] for o in raw_s["observations"]]
        stream_ready = all(seq < issue_seq for seq in mapping_seqs)
        entry = {
            "coordinate": c,
            "present": True,
            "value_as_originally_labeled": raw_s.get("value"),
            "interval_ms_at_citation_anchors": iv.get("interval_ms"),
            "interval_audit": iv.get("estimates"),
            "interval_status": iv["status"],
            "assured_phase_under_schedule_then": loc.get("assured_phase"),
            "possible_phases_under_schedule_then": loc.get("possible_phases"),
            "possible_locations": loc.get("possible_locations"),
            "crosses_boundary": loc.get("crosses_boundary"),
            "channel_mapping_seqs": mapping_seqs,
            "channel_mapping_in_stream_before_issue": stream_ready,
        }
        if not stream_ready:
            entry["note"] = (
                f"样本号→tick/值的 batch 记录 seq={mapping_seqs} 在 issue seq{issue_seq} "
                "之后才送入回放流；引用本身先给出了样本坐标，这里用原始标签台账补全映射，"
                "但对时区间只用引用前已送达的锚点"
            )
        basis_sources[d] = entry
        if iv.get("interval_ms"):
            source_intervals[d] = {"coordinate": c, "interval_ms": iv["interval_ms"]}

    pair_basis = None
    ds = list(srcs.keys())
    if len(ds) >= 2 and ds[0] in source_intervals and ds[1] in source_intervals:
        a = source_intervals[ds[0]]
        b = source_intervals[ds[1]]
        pair_basis = pair_relation(a, b, tolerance)

    supported = True
    for d, entry in basis_sources.items():
        if not entry or not entry.get("present"):
            supported = False
            continue
        if entry.get("interval_status") != "anchored":
            supported = False
            notes.append(f"{entry['coordinate']} 在引用前没有可用 sync+ground 锚点")
            continue
        if entry.get("assured_phase_under_schedule_then") != cited_phase:
            supported = False
            notes.append(
                f"{entry['coordinate']} 用引用前锚点只能保证属于 "
                f"{entry.get('assured_phase_under_schedule_then')}，"
                f"可能工况 {entry.get('possible_phases_under_schedule_then')}，"
                f"不能保证属于引用工况 {cited_phase}"
            )
    if pair_basis is not None and not pair_basis.get("assured"):
        # 宽区间下可能无法 assured，但仍记录 possible；不直接判历史结论伪造，
        # 而是把“当时是否足以 assured 配对”作为依据强度保留。
        notes.append("引用前锚点传播出的区间不能保证两通道样本在误差内对齐")

    return {
        "issue_seq": issue_seq,
        "cutoff_seq": issue_seq - 1,
        "anchors_used": [
            {"device": d, "boot": b, "pulse": a["pulse"],
             "seq_sync": a["seq_sync"], "seq_ground": a["seq_ground"]}
            for (d, b), aa in sorted(anchors_pre.items()) for a in aa
        ],
        "schedule_phases_then": phases_pre,
        "handoffs_known_then": handoffs_pre,
        "tolerance_ms": tolerance,
        "sources": basis_sources,
        "pair": pair_basis,
        "geometric_basis_supported_cited_phase": supported,
        "assured_pair_at_citation": bool(pair_basis and pair_basis.get("assured")),
        "notes_zh": notes,
        "evidence_seqs_in_stream_before_issue": [r["seq"] for r in pre_rows],
    }


def _find_retag_target(rows: list[dict], packet: str | None, packet_seq: int | None) -> dict | None:
    by_seq = {r["seq"]: r for r in rows}
    if packet_seq is not None and packet_seq in by_seq:
        return by_seq[packet_seq]
    if packet is not None:
        return next((r for r in rows if r.get("packet") == packet
                     and r.get("kind") == "batch"), None)
    return None


def _retag_coordinate_map(rows: list[dict], retags: dict[str, dict]) -> dict[str, dict]:
    """构造 “被移走的旧坐标 -> 新坐标/retag seq” 映射。"""
    mapping: dict[str, dict] = {}
    for tag in retags.values():
        target = _find_retag_target(rows, tag.get("packet"), tag.get("packet_seq"))
        if not target:
            continue
        first = target.get("first")
        device = target["device"]
        old_c = coord(device, tag["from_boot"], first)
        new_c = coord(device, tag["to_boot"], first)
        mapping[old_c] = {"new_coordinate": new_c, "retag_seq": tag["seq"],
                          "packet": tag.get("packet") or target.get("packet")}
    return mapping


def _build_citations(rows, sample_view, index, phases, pairs, tolerance,
                     basis_lookup, retags, anchors) -> list[dict]:
    out = []
    retag_map = _retag_coordinate_map(rows, retags)
    for row in rows:
        if row.get("kind") != "issue":
            continue
        srcs = row.get("sources", {})
        coords = {d: coord(d, ref.get("boot"), ref.get("sample")) for d, ref in srcs.items()}
        current = {d: index.get(c) for d, c in coords.items()}

        moved: dict[str, dict] = {}
        for d, c in list(coords.items()):
            if current[d] is not None:
                continue
            if c in retag_map:
                moved[d] = retag_map[c]
                current[d] = index.get(retag_map[c]["new_coordinate"])

        cited_phase = row.get("phase")
        statuses = []
        needs = False
        trigger_seqs: set[int] = set()
        summary_parts = []
        cutoff = int(row["seq"]) - 1

        for d, s in current.items():
            if d in moved:
                statuses.append({"device": d, "status": "source_retagged",
                                 "coordinate_before": coords[d], **moved[d]})
                needs = True
                trigger_seqs.add(moved[d]["retag_seq"])
                summary_parts.append(
                    f"{d} 引用坐标 {coords[d]} 已被 retag(seq {moved[d]['retag_seq']}) "
                    f"移至 {moved[d]['new_coordinate']}"
                )
                continue
            if s is None:
                statuses.append({"device": d, "status": "source_missing", "coordinate": coords[d]})
                needs = True
                summary_parts.append(f"{d} 引用坐标 {coords[d]} 在当前资料中不存在")
                continue
            ap = s.get("assured_phase")
            pp = s.get("possible_phases", [])
            if s.get("interval_conflict"):
                st = "conflict"
                needs = True
            elif s.get("interval_status") == "unanchored":
                st = "unverifiable"
                needs = True
            elif ap == cited_phase:
                st = "upheld"
            elif cited_phase in pp:
                st = "ambiguous"
                needs = True
            else:
                st = "phase_changed"
                needs = True
            statuses.append({
                "device": d, "status": st, "coordinate": s["coordinate"],
                "interval_ms": s.get("interval_ms"),
                "assured_phase": ap, "possible_phases": pp,
            })
            if st == "phase_changed":
                summary_parts.append(
                    f"{d} {s['coordinate']} 当前唯一保证属于 {ap}，不再属于引用工况 {cited_phase}"
                )
            elif st == "ambiguous":
                summary_parts.append(
                    f"{d} {s['coordinate']} 区间跨边界，{cited_phase} 只是可能工况 {pp}"
                )
            elif st in ("conflict", "unverifiable"):
                summary_parts.append(f"{d} {s['coordinate']} 当前状态 {st}，不能维持引用结论")

        # 引用之后新增的相关锚点 / handoff / retag 都是可能触发重验的证据。
        for d, ref in srcs.items():
            for a in anchors.get((d, ref.get("boot")), []):
                if a["seq_sync"] > cutoff:
                    trigger_seqs.add(a["seq_sync"])
                if a["seq_ground"] > cutoff:
                    trigger_seqs.add(a["seq_ground"])
        for r in rows:
            if r["seq"] <= cutoff:
                continue
            if r.get("kind") == "handoff" and (
                r.get("left") == cited_phase or r.get("right") == cited_phase
            ):
                trigger_seqs.add(r["seq"])
            if r.get("kind") == "retag":
                if any(r["seq"] == m.get("retag_seq") for m in moved.values()):
                    trigger_seqs.add(r["seq"])

        # 配对现状：优先用引用坐标（或 retag 后坐标）查找。
        pair_now = None
        ds = list(srcs.keys())
        if len(ds) >= 2:
            ca = (current.get(ds[0]) or {}).get("coordinate")
            cb = (current.get(ds[1]) or {}).get("coordinate")
            for pp in pairs:
                if {pp["a"], pp["b"]} == {ca, cb}:
                    pair_now = pp
                    break
            if pair_now and not pair_now.get("confident_merge"):
                # 坐标仍在但已不能 confident_merge，也意味着引用的同段依据变化。
                if not needs and pair_now.get("assured") is False:
                    summary_parts.append("两个引用样本在当前区间下不再能 assured 配对")
                    needs = True

        basis = basis_lookup.get(row["seq"])
        verdict = "upheld" if not needs else "affected"
        out.append({
            "issue_seq": row["seq"],
            "draft": row.get("draft"),
            "cited_at_ms": row.get("at_ms"),
            "cited_phase": cited_phase,
            "sources": coords,
            "basis_frozen_at_citation": basis,
            "current_source_status": statuses,
            "current_pair": pair_now,
            "status": verdict,
            "needs_reverification": needs,
            "basis_supported_at_citation": (basis or {}).get(
                "geometric_basis_supported_cited_phase"
            ),
            "trigger_evidence_seqs": sorted(trigger_seqs),
            "impact_summary_zh": (
                "；".join(summary_parts)
                if summary_parts else
                f"{row.get('draft')} 引用的 {cited_phase} 样本与通道依据在当前证据下仍然成立"
            ),
            "provenance": list(coords.values()),
        })
    return out


# ---------------------------------------------------------------------------
# 顶层入口
# ---------------------------------------------------------------------------


def resolve_tick(
    rows: list[dict],
    devices: dict,
    policy: dict,
    device: str,
    boot: str,
    tick: float,
    *,
    upto_seq: int | None = None,
) -> dict:
    """直接回答“某设备某 boot 的局部 tick 可能落在哪段真实时间/工况”。

    返回时间闭区间、逐锚点传播明细，以及应用 handoff 后的工况归属
    （possible_phases / assured_phase / possible_locations）。绝不返回中点结论。
    """
    visible = rows_until(rows, upto_seq)
    anchors = build_anchors(visible).get((device, boot), [])
    iv = tick_interval(tick, device_caps(device, devices), anchors)
    phases, _ = apply_handoffs(policy.get("phases", []), visible)
    location = locate_in_phases(iv.get("interval_ms"), phases) if iv.get("interval_ms") else {
        "status": iv["status"], "possible_phases": [], "possible_locations": [],
        "assured_phase": None, "crosses_boundary": False,
    }
    return {"device": device, "boot": boot, "tick": tick, **iv, **location}


def build_report(
    rows: list[dict],
    devices: dict,
    policy: dict,
    *,
    upto_seq: int | None = None,
) -> dict:
    """生成完整报告，并为每条 issue 预计算“引用当时”的冻结依据。"""
    visible = rows_until(rows, upto_seq)
    # 先构造各 issue 的历史依据（始终基于完整 rows 截断到 issue seq-1，
    # 但不能超过本次报告的 upto_seq）。
    basis_lookup: dict[int, dict] = {}
    for row in visible:
        if row.get("kind") == "issue":
            basis_upto = int(row["seq"]) - 1
            if upto_seq is not None:
                basis_upto = min(basis_upto, int(upto_seq))
            basis_lookup[row["seq"]] = build_citation_basis(rows, devices, policy, row)
            # build_citation_basis 内部按 issue seq-1 截断；若报告本身更早，
            # 上面仍用全量 rows 但 cutoff 已固定为 issue seq-1，语义正确。
    report = analyze_scene(
        rows, devices, policy,
        upto_seq=upto_seq,
        include_citations=True,
        basis_lookup=basis_lookup,
    )
    return report


def build_report_from_files(
    scene: str | Path | None = None,
    devices_path: str | Path | None = None,
    policy_path: str | Path | None = None,
    *,
    upto_seq: int | None = None,
    state_path: str | Path | None = None,
) -> dict:
    root = Path(__file__).resolve().parent
    if state_path:
        state = load_json(state_path)
        rows = state.get("rows", [])
    else:
        rows = load_rows(scene or root / "observations.ndjson")
    devices = load_json(devices_path or root / "devices.json")
    policy = load_json(policy_path or root / "policy.json")
    return build_report(rows, devices, policy, upto_seq=upto_seq)


def _json_safe(value):
    return value  # 所有内容本来就是 dict/list/原始类型；保留扩展点。


# ---------------------------------------------------------------------------
# 版本比较
# ---------------------------------------------------------------------------


def compare_reports(old: dict, new: dict) -> dict:
    """比较前后两版工况记录；每条变化都带设备/开机段/采样号溯源。"""
    changes: list[dict] = []

    old_ev = old.get("evidence", {})
    new_ev = new.get("evidence", {})
    changes.append({
        "kind": "evidence_range",
        "summary_zh": f"证据范围 seq≤{old_ev.get('upto_seq')}（{old_ev.get('rows_considered')} 行）"
                      f" → seq≤{new_ev.get('upto_seq')}（{new_ev.get('rows_considered')} 行）",
        "before": {"upto_seq": old_ev.get("upto_seq")},
        "after": {"upto_seq": new_ev.get("upto_seq")},
        "provenance": [],
    })

    # 工况边界。
    op = {p["id"]: p for p in old.get("schedule", {}).get("phases", [])}
    np = {p["id"]: p for p in new.get("schedule", {}).get("phases", [])}
    for pid in sorted(set(op) | set(np)):
        a, b = op.get(pid), np.get(pid)
        if a != b:
            changes.append({
                "kind": "phase_schedule",
                "phase": pid,
                "summary_zh": f"工况 {pid} 时间窗 {None if not a else [a.get('start'), a.get('end')]}"
                              f" → {None if not b else [b.get('start'), b.get('end')]}",
                "before": a, "after": b,
                "provenance": [f"handoff seq {h.get('seq')}" for h in new.get("schedule", {}).get("handoffs", [])],
            })

    # 样本增删与归属/区间变化。
    oi = old.get("sample_index", {})
    ni = new.get("sample_index", {})
    for c in sorted(set(ni) - set(oi)):
        s = ni[c]
        changes.append({
            "kind": "sample_added", "coordinate": c,
            "summary_zh": f"新增样本 {c}={s.get('value')}，区间 {s.get('interval_ms')}，"
                          f"保证工况={s.get('assured_phase')}，可能={s.get('possible_phases')}",
            "after": s, "provenance": [c],
        })
    for c in sorted(set(oi) - set(ni)):
        changes.append({
            "kind": "sample_removed", "coordinate": c,
            "summary_zh": f"样本 {c} 在新版坐标中消失（可能被 retag 移走）",
            "before": oi[c], "provenance": [c],
        })
    for c in sorted(set(oi) & set(ni)):
        a, b = oi[c], ni[c]
        diffs = []
        for key in ("interval_ms", "assured_phase", "possible_phases", "value"):
            if a.get(key) != b.get(key):
                diffs.append(key)
        if diffs:
            before_part = {k: _disp_value(k, a.get(k)) for k in diffs}
            after_part = {k: _disp_value(k, b.get(k)) for k in diffs}
            changes.append({
                "kind": "sample_disposition", "coordinate": c, "fields": diffs,
                "summary_zh": f"样本 {c} 的 {diffs} 发生变化：{before_part} → {after_part}",
                "before": before_part,
                "after": after_part,
                "provenance": [c],
            })

    # 工况结论变化。
    opr = {p["id"]: p for p in old.get("phases", [])}
    npr = {p["id"]: p for p in new.get("phases", [])}
    for pid in sorted(set(opr) | set(npr)):
        a, b = opr.get(pid), npr.get(pid)
        if not a or not b:
            continue
        if a.get("status") != b.get("status"):
            changes.append({
                "kind": "phase_status", "phase": pid,
                "summary_zh": f"工况 {pid} 交验状态 {a.get('status')} → {b.get('status')}",
                "before": a.get("status"), "after": b.get("status"),
                "provenance": [pid],
            })
        ah = [f"{h.get('code')}:{h.get('message')}" for h in a.get("holds", []) + a.get("blockers", [])]
        bh = [f"{h.get('code')}:{h.get('message')}" for h in b.get("holds", []) + b.get("blockers", [])]
        removed_h = [h for h in ah if h not in bh]
        added_h = [h for h in bh if h not in ah]
        if removed_h or added_h:
            coords = sorted({c for h in b.get("holds", []) + b.get("blockers", [])
                             for c in h.get("coordinates", [])}) or [pid]
            changes.append({
                "kind": "phase_readiness", "phase": pid,
                "summary_zh": f"工况 {pid} 保留/阻塞项变化；新增 {len(added_h)} 项，解除 {len(removed_h)} 项",
                "added": added_h, "resolved": removed_h,
                "provenance": coords,
            })
        aj = (a.get("peaks", {}).get("joint_peak") or {}).get("coordinates")
        bj = (b.get("peaks", {}).get("joint_peak") or {}).get("coordinates")
        if aj != bj:
            changes.append({
                "kind": "joint_peak", "phase": pid,
                "summary_zh": f"工况 {pid} 联合峰值坐标 {aj} → {bj}",
                "before": aj, "after": bj,
                "provenance": list((bj or aj or {}).values()) if isinstance(bj or aj, dict) else [pid],
            })
        ap = {p["a"] + "|" + p["b"] for p in a.get("confident_pairs", [])}
        bp = {p["a"] + "|" + p["b"] for p in b.get("confident_pairs", [])}
        for pair in sorted(bp - ap):
            changes.append({"kind": "confident_pair_added", "phase": pid,
                            "summary_zh": f"工况 {pid} 新增可保证对齐样本对 {pair}",
                            "provenance": pair.split("|")})
        for pair in sorted(ap - bp):
            changes.append({"kind": "confident_pair_removed", "phase": pid,
                            "summary_zh": f"工况 {pid} 失去可保证对齐样本对 {pair}",
                            "provenance": pair.split("|")})

    # 引用复核状态变化。
    oc = {c.get("draft") or str(c.get("issue_seq")): c for c in old.get("citations", [])}
    nc = {c.get("draft") or str(c.get("issue_seq")): c for c in new.get("citations", [])}
    for key in sorted(set(oc) | set(nc)):
        a, b = oc.get(key), nc.get(key)
        if a and b and a.get("status") != b.get("status"):
            changes.append({
                "kind": "citation_impact", "draft": key,
                "summary_zh": f"正式引用 {key} 复核结论 {a.get('status')} → {b.get('status')}：{b.get('impact_summary_zh')}",
                "before": a.get("status"), "after": b.get("status"),
                "trigger_evidence_seqs": b.get("trigger_evidence_seqs"),
                "provenance": b.get("provenance", []),
            })
        elif b and not a:
            changes.append({"kind": "citation_added", "draft": key,
                            "summary_zh": f"新版包含引用 {key}：{b.get('impact_summary_zh')}",
                            "provenance": b.get("provenance", [])})

    # retag 变化。
    old_tags = {t["seq"]: t for t in old.get("retag_impacts", [])}
    for t in new.get("retag_impacts", []):
        if t["seq"] not in old_tags:
            changes.append({
                "kind": "retag", "seq": t["seq"],
                "summary_zh": t["message"],
                "provenance": [c for c in (t.get("coordinate_before"), t.get("coordinate_after")) if c],
                "citations_affected": t.get("citations_affected"),
            })

    return {
        "schema": "trialdesk.diff/v1",
        "old_upto_seq": old_ev.get("upto_seq"),
        "new_upto_seq": new_ev.get("upto_seq"),
        "change_count": len(changes),
        "changes": changes,
    }


def _disp(sample: dict) -> dict:
    return {
        "interval_ms": sample.get("interval_ms"),
        "assured_phase": sample.get("assured_phase"),
        "possible_phases": sample.get("possible_phases"),
        "value": sample.get("value"),
    }


def _disp_value(key: str, value):
    if key == "interval_ms" and value:
        return f"[{value[0]}, {value[1]}]ms"
    return value


if __name__ == "__main__":  # 允许 python3 reconcile.py ...
    from analyze import main as _main
    raise SystemExit(_main())
