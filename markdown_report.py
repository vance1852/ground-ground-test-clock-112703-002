"""把 reconcile 报告/版本比较渲染成工程师可复核的中文 Markdown 记录。"""

from __future__ import annotations

from typing import Any

STATUS_ZH = {
    "deliverable": "可交验",
    "deliverable_with_holds": "可交验（含保留项）",
    "blocked": "不具备交验条件",
    "upheld": "维持引用",
    "affected": "受影响/需重新交验",
}

SOURCE_STATUS_ZH = {
    "upheld": "仍支持",
    "phase_changed": "工况已改变",
    "ambiguous": "区间跨边界/工况不确定",
    "source_retagged": "坐标已被 retag 更正",
    "source_missing": "坐标缺失",
    "unverifiable": "无法对时",
    "conflict": "证据冲突",
}


def _iv(s: dict | None) -> str:
    if not s:
        return "—"
    iv = s.get("interval_ms") if "interval_ms" in s else s.get("interval_ms_at_citation_anchors")
    if not iv:
        return f"不可定位({s.get('interval_status', '无区间')})"
    return f"[{iv[0]}, {iv[1]}] ms"


def render_markdown(rep: dict) -> str:
    lines: list[str] = []
    ev = rep["evidence"]
    lines.append("# 地面牵引/回充联调 — 对时与工况交验复核记录")
    lines.append("")
    lines.append(
        f"- 报告结构：`{rep['schema']}`；证据范围：回放 seq ≤ **{ev['upto_seq']}**"
        f"（{ev['rows_considered']} 行，最大 seq {ev['max_seq']}）"
    )
    pol = rep["policy"]
    lines.append(f"- 参考时间单位：{pol['reference_unit']}；通道配对允许误差：±{pol['pair_tolerance_ms']} ms；"
                 f"必备通道：{', '.join(pol['required'])}")
    if rep["schedule"]["handoffs"]:
        hs = ", ".join(f"seq {h['seq']} {h['left']}|{h['right']} 边界 {h['old_end']}→{h['new_end']}"
                       for h in rep["schedule"]["handoffs"])
        lines.append(f"- 已应用的 handoff 分段修订：{hs}")
    lines.append("- 所有样本时刻均以**闭区间**表达；工况归属保留全部可能集合，不使用中点硬凑。")
    lines.append("")

    # 1. 结论摘要
    lines.append("## 1. 工况交验结论摘要")
    lines.append("")
    lines.append("| 工况 | 时间窗 [起,止) ms | 结论 | assured 配对数 | 联合峰值坐标 | 保留/阻塞 |")
    lines.append("|---|---|---|---:|---|---|")
    for p in rep["phases"]:
        jp = p["peaks"]["joint_peak"]
        jpc = "—" if not jp else " / ".join(jp["coordinates"].values())
        nh = len(p["holds"])
        nb = len(p["blockers"])
        extra = f"{nb} 阻塞 / {nh} 保留" if nb or nh else "无"
        lines.append(
            f"| {p['id']} | [{p['start']}, {p['end']}) | **{STATUS_ZH.get(p['status'], p['status'])}** "
            f"| {len(p['confident_pairs'])} | {jpc} | {extra} |"
        )
    lines.append("")

    # 2. 引用复核（最优先展示，因为涉及正式结论）
    lines.append("## 2. 正式引用记录（issue）的当时依据与当前复核")
    lines.append("")
    if not rep["citations"]:
        lines.append("_本场景没有 issue 引用。_")
    for c in rep["citations"]:
        lines.append(f"### {c['draft']}（issue seq {c['issue_seq']}，引用工况 `{c['cited_phase']}`）")
        lines.append("")
        lines.append(f"- 当前复核：**{STATUS_ZH.get(c['status'], c['status'])}**；"
                     f"需重新交验：{'是' if c['needs_reverification'] else '否'}；"
                     f"触发证据 seq：{c['trigger_evidence_seqs'] or '无'}")
        lines.append(f"- 影响说明：{c['impact_summary_zh']}")
        b = c.get("basis_frozen_at_citation") or {}
        lines.append(
            f"- 已冻结的引用时依据（seq≤{b.get('cutoff_seq')}）："
            f"几何依据支持引用工况＝**{b.get('geometric_basis_supported_cited_phase')}**，"
            f"当时可 assured 配对＝**{b.get('assured_pair_at_citation')}**，"
            f"使用锚点 {[a['pulse'] for a in b.get('anchors_used', [])]}"
        )
        if b.get("pair"):
            pr = b["pair"]
            lines.append(
                f"  - 当时两引用坐标区间距离：最近 {pr['min_distance_ms']} ms，"
                f"最远 {pr['max_distance_ms']} ms（误差 ±{pr['tolerance_ms']}），"
                f"assured={pr['assured']}"
            )
        for d, src in (b.get("sources") or {}).items():
            if not src:
                continue
            if src.get("present"):
                lines.append(
                    f"  - 当时依据 {d} `{src['coordinate']}`：区间 "
                    f"{src.get('interval_ms_at_citation_anchors')}，"
                    f"当时分段下保证工况={src.get('assured_phase_under_schedule_then')}，"
                    f"可能={src.get('possible_phases_under_schedule_then')}"
                )
                if not src.get("channel_mapping_in_stream_before_issue"):
                    lines.append(f"    - 注：{src.get('note')}")
            else:
                lines.append(f"  - 当时依据 {d}：{src.get('note')}")
        if b.get("notes_zh"):
            for n in b["notes_zh"]:
                lines.append(f"  - 依据保留说明：{n}")
        lines.append("- 当前各引用坐标状态：")
        for st in c["current_source_status"]:
            label = SOURCE_STATUS_ZH.get(st["status"], st["status"])
            lines.append(
                f"  - `{st.get('coordinate', st.get('coordinate_before'))}` → **{label}**；"
                f"当前区间 {st.get('interval_ms')}，保证工况={st.get('assured_phase')}，"
                f"可能={st.get('possible_phases')}"
                + (f"；retag 至 {st.get('new_coordinate')} (seq {st.get('retag_seq')})"
                   if st.get("new_coordinate") else "")
            )
        cp = c.get("current_pair")
        if cp:
            lines.append(
                f"- 当前引用坐标配对：最近 {cp['min_distance_ms']} / 最远 {cp['max_distance_ms']} ms，"
                f"assured={cp['assured']}，confident_merge={cp.get('confident_merge')}"
            )
        lines.append("")

    # 3. retag / 更正影响
    lines.append("## 3. 开机号更正（retag）与待重验片段")
    lines.append("")
    if not rep["retag_impacts"]:
        lines.append("_无 retag。_")
    for t in rep["retag_impacts"]:
        lines.append(
            f"- seq {t['seq']} 包 `{t['packet']}`（包记录 seq {t['packet_seq']}）："
            f"`{t['coordinate_before']}` → **`{t['coordinate_after']}`**；"
            f"新区间 {t['new_interval_ms']}，可能工况 {t['new_possible_phases']}；"
            f"需重验工况 {t['phases_to_reverify']}；"
            f"波及正式引用 {t['citations_affected'] or '无'}"
        )
    lines.append("")

    # 4. 每个工况的明细
    lines.append("## 4. 工况明细：实际样本、区间、配对、峰值")
    for p in rep["phases"]:
        lines.append("")
        lines.append(f"### 工况 `{p['id']}` [{p['start']}, {p['end']}) — "
                     f"{STATUS_ZH.get(p['status'], p['status'])}")
        for d, dd in p["devices"].items():
            lines.append(
                f"- 通道 **{d}**（boot {dd['boots']}）：保证在段内样本 "
                f"{[s['sample'] for s in dd['assured_samples']]}；"
                f"跨边界/不确定样本 {[s['sample'] for s in dd['boundary_or_uncertain_samples']]}"
            )
            for cont in dd.get("continuity", []):
                lines.append(f"  - 实际连续段(runs)：{cont['runs']}；断口 {len(cont['gaps'])} 处")
        pp = p["peaks"]["per_device"]
        for d, pk in pp.items():
            if not pk:
                lines.append(f"- 峰值 **{d}**：段内无保证样本")
                continue
            extra = "" if pk["peak_is_stable"] else \
                f"；注意若纳入边界可能样本，更高值={pk['boundary_samples_with_higher_value']}"
            lines.append(f"- 峰值 **{d}**：{pk['value']} @ {pk['coordinates']}{extra}")
        jp = p["peaks"]["joint_peak"]
        if jp:
            lines.append(f"- **联合峰值结论**：{jp['conclusion']}")
        else:
            lines.append(f"- 联合峰值：{p['peaks']['note']}")
        if p["confident_pairs"]:
            lines.append("- 可保证对齐并同段的样本对：")
            for q in p["confident_pairs"]:
                lines.append(f"  - {q['a']} ↔ {q['b']}：最远偏差 {q['max_distance_ms']} ms "
                             f"≤ {q['tolerance_ms']}，唯一配对={q.get('unique')}")
        if p.get("phase_uncertain_pairs"):
            lines.append("- 通道上可 assured 对齐、但时间区间跨工况边界，**工况归属须保留不确定**的样本对：")
            for q in p["phase_uncertain_pairs"]:
                lines.append(f"  - {q['a']} ↔ {q['b']}：最远偏差 {q['max_distance_ms']} ms "
                             f"≤ {q['tolerance_ms']}，唯一配对={q.get('unique')}；"
                             f"共同可能工况={q['common_possible_phases']}")
        if p.get("weak_pairs"):
            lines.append("- 配对本身仅“可能”在误差内、**不得当作确定同刻硬合并**的样本对：")
            for q in p["weak_pairs"]:
                lines.append(f"  - {q['a']} ↔ {q['b']}：最近 {q['min_distance_ms']} / "
                             f"最远 {q['max_distance_ms']} ms，assured={q['assured']}，"
                             f"共同可能工况={q['common_possible_phases']}")
        if p["blockers"]:
            lines.append("- 阻塞项：")
            for b in p["blockers"]:
                lines.append(f"  - [{b['code']}] {b['message']}")
        if p["holds"]:
            lines.append("- 保留项：")
            for h in p["holds"]:
                lines.append(f"  - [{h['code']}] {h['message']}")
        if p["awaiting"]:
            lines.append("- 需等待/补交的材料：")
            for a in dict.fromkeys(p["awaiting"]):
                lines.append(f"  - ⏳ {a}")

    # 5. 全部等待材料
    lines.append("")
    lines.append("## 5. 待材料清单（跨工况汇总）")
    lines.append("")
    if not rep["waiting"]:
        lines.append("_无：所有工况核心证据齐全（边界误差内的固有不确定性已在明细标注）。_")
    for w in rep["waiting"]:
        coords = f" {w.get('coordinates')}" if w.get("coordinates") else ""
        lines.append(f"- [{w['severity']}] 工况 {w.get('phase')} `{w.get('code')}`{coords}：{w['material']}")

    # 6. 对时钟模型与溯源
    lines.append("")
    lines.append("## 6. 对时锚点（设备/开机段 → 地面参考）")
    lines.append("")
    lines.append("| 时钟坐标 | 模数 | tick 周期 ms | ppm | 锚点数 | 锚点(pulse/tick→ms±err, seq) |")
    lines.append("|---|---:|---:|---:|---:|---|")
    for key, clk in rep["clocks"].items():
        caps = clk["caps"]
        anchors = "; ".join(
            f"{a['pulse']}:{a['local_tick']}→{a['reference_ms']}±{a['err_ms']}"
            f"(sync seq{a['seq_sync']}/g seq{a['seq_ground']})"
            for a in clk["anchors"]
        ) or "无可用锚点"
        lines.append(
            f"| {clk['device']}/{clk['boot']} | {caps.get('tick_mod')} | {caps.get('period_ms')} "
            f"| {caps.get('ppm')} | {clk['anchor_count']} | {anchors} |"
        )

    lines.append("")
    lines.append("## 7. 全部样本区间与溯源索引")
    lines.append("")
    lines.append("| 坐标 | 值 | 区间 ms | 区间状态 | 保证工况 | 可能位置 | 交付 seq/包 |")
    lines.append("|---|---:|---|---|---|---|---|")
    for s in rep["samples"]:
        prov = ", ".join(
            f"seq{d['seq']}" + (f"/{d['packet']}" if d.get("packet") else "")
            + ("(retag)" if d.get("retagged") else "")
            for d in s.get("provenance", [])
        )
        if s.get("arrived_ms") is not None:
            late = s.get("lateness_ms")
            prov += f"；到达 {s['arrived_ms']}" + (f"（滞后区间上界 {late} ms）" if late is not None else "")
        loc = ",".join(s.get("possible_locations", []))
        lines.append(
            f"| {s['coordinate']} | {s.get('value')} | {_iv(s)} | {s.get('interval_status')} "
            f"| {s.get('assured_phase') or '—'} | {loc} | {prov} |"
        )
    lines.append("")
    lines.append("> 复核方法：区间由每个 sync+ground 锚点按 period_ms 与 ±ppm 漂移分别前/后传播后取交集；"
                 "新增可靠脉冲只会收窄交集，交集为空即证据冲突。arrived_ms/网关收到时刻不参与采样时刻计算。")
    return "\n".join(lines) + "\n"


def render_diff_markdown(diff: dict) -> str:
    zh_kind = {
        "evidence_range": "证据范围",
        "phase_schedule": "工况时间窗",
        "sample_added": "新增样本",
        "sample_removed": "样本消失/移走",
        "sample_disposition": "样本归属变化",
        "phase_status": "交验状态",
        "phase_readiness": "准备/保留项变化",
        "joint_peak": "联合峰值",
        "confident_pair_added": "新增可对齐对",
        "confident_pair_removed": "失去可对齐对",
        "citation_impact": "引用影响",
        "citation_added": "新增引用",
        "retag": "retag 更正",
    }
    lines = [
        "# 前后两版工况记录比较（带原始设备/开机段/采样号溯源）",
        "",
        f"- 旧版证据 seq≤{diff['old_upto_seq']}；新版 seq≤{diff['new_upto_seq']}；"
        f"共 **{diff['change_count']}** 项变化。",
        "",
        "| 类别 | 说明 | 溯源坐标 |",
        "|---|---|---|",
    ]
    for ch in diff["changes"]:
        prov = "<br>".join(str(x) for x in ch.get("provenance", [])) or "—"
        lines.append(
            f"| {zh_kind.get(ch['kind'], ch['kind'])} | {ch['summary_zh']} | {prov} |"
        )
    lines.append("")
    return "\n".join(lines) + "\n"
