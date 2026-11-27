#!/usr/bin/env python3
"""试验场多设备对时与工况交验本地工具（Python 3.11 标准库）。

常用：
  python3 analyze.py report --markdown reports/current.md --out reports/current.json
  python3 analyze.py phase slow
  python3 analyze.py pull --url http://127.0.0.1:8765 --state states/desk.json --limit 8
  python3 analyze.py pull --url http://127.0.0.1:8765 --state states/desk.json      # 恢复续传
  python3 analyze.py ingest --scene observations.ndjson --state states/desk.json
  python3 analyze.py compare reports/v1.json reports/v2.json \\
      --markdown reports/diff.md --out reports/diff.json
  python3 analyze.py demo
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import reconcile as R
from markdown_report import render_diff_markdown, render_markdown

ROOT = Path(__file__).resolve().parent


def _default(name: str) -> Path:
    return ROOT / name


def _load_inputs(args) -> tuple[list[dict], dict, dict]:
    devices = R.load_json(getattr(args, "devices", None) or _default("devices.json"))
    policy = R.load_json(getattr(args, "policy", None) or _default("policy.json"))
    state = getattr(args, "state", None)
    scene = getattr(args, "scene", None)
    if state:
        st = R.load_json(state) if Path(state).exists() else {"rows": []}
        rows = st.get("rows", [])
        if not rows and scene:
            rows = R.load_rows(scene)
    elif scene:
        rows = R.load_rows(scene)
    else:
        rows = R.load_rows(_default("observations.ndjson"))
    return rows, devices, policy


def _write_outputs(report: dict, args) -> None:
    if getattr(args, "out", None):
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[write] JSON 报告 -> {out}")
    if getattr(args, "markdown", None):
        md = Path(args.markdown)
        md.parent.mkdir(parents=True, exist_ok=True)
        md.write_text(render_markdown(report), encoding="utf-8")
        print(f"[write] Markdown 交验记录 -> {md}")
    if not getattr(args, "out", None) and not getattr(args, "markdown", None):
        json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
        print()


def cmd_report(args) -> int:
    rows, devices, policy = _load_inputs(args)
    report = R.build_report(rows, devices, policy, upto_seq=args.upto_seq)
    if args.out or args.markdown:
        _write_outputs(report, args)
    if args.summary:
        print_summary(report)
    elif not args.out and not args.markdown:
        json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
        print()
    return 0


def print_summary(report: dict) -> None:
    print(f"证据 seq≤{report['evidence']['upto_seq']}，"
          f"{len(report['samples'])} 个样本坐标，{len(report['pairs'])} 个候选对")
    for p in report["phases"]:
        jp = p["peaks"]["joint_peak"]
        peak = "无 assured 联合峰值" if not jp else (
            "联合峰值 " + ",".join(jp["coordinates"].values())
            + " 值 " + json.dumps(jp["values"], ensure_ascii=False))
        print(f"  - {p['id']:7s} {p['status']:24s} confident_pairs={len(p['confident_pairs'])} {peak}")
    for c in report["citations"]:
        print(f"  * 引用 {c['draft']}: {c['status']} — {c['impact_summary_zh']}")
    print(f"  待材料 {len(report['waiting'])} 项；retag 影响 {len(report['retag_impacts'])} 项")


def cmd_phase(args) -> int:
    rows, devices, policy = _load_inputs(args)
    report = R.build_report(rows, devices, policy, upto_seq=args.upto_seq)
    match = next((p for p in report["phases"] if p["id"] == args.phase_id), None)
    if match is None:
        print(f"没有工况 {args.phase_id}；可选 {[p['id'] for p in report['phases']]}", file=sys.stderr)
        return 2
    if args.json:
        json.dump(match, sys.stdout, ensure_ascii=False, indent=2)
        print()
        return 0
    # 文本“准备情况”视图，适合当班快速核对。
    print(f"工况 {match['id']} [{match['start']},{match['end']}) -> {match['status']}")
    for d, dd in match["devices"].items():
        print(f"  {d}: assured={[s['coordinate'] + '=' + str(s['value']) for s in dd['assured_samples']]}")
        print(f"       uncertain={[s['coordinate'] for s in dd['boundary_or_uncertain_samples']]}")
        for cc in dd["missing_declared"]:
            print(f"       close seq{cc['close_seq']} 缺 {cc['missing_sample_numbers']}")
    for q in match["confident_pairs"]:
        print(f"  ✓ 可合并且同段 {q['a']} ↔ {q['b']} (maxΔ={q['max_distance_ms']}ms)")
    for q in match.get("phase_uncertain_pairs", []):
        print(f"  ~ 可对齐但工况跨边界 {q['a']} ↔ {q['b']} "
              f"(maxΔ={q['max_distance_ms']}ms, 共同可能={q['common_possible_phases']})")
    for q in match.get("weak_pairs", []):
        print(f"  ? 仅可能配对，禁止硬合 {q['a']} ↔ {q['b']} "
              f"(minΔ={q['min_distance_ms']},maxΔ={q['max_distance_ms']}ms)")
    jp = match["peaks"]["joint_peak"]
    print("  峰值:", jp["conclusion"] if jp else match["peaks"]["note"])
    for a in dict.fromkeys(match["awaiting"]):
        print(f"  ⏳ 等待: {a}")
    return 0


def cmd_pull(args) -> int:
    import desk_session as S
    summary = S.pull_pages(args.state, args.url, limit=args.limit, max_pages=args.max_pages)
    print(json.dumps(summary, ensure_ascii=False))
    return 0


def cmd_ingest(args) -> int:
    import desk_session as S
    state = S.load_state(args.state)
    rows = R.load_rows(args.scene)
    before = len(state["rows"])
    S.merge_rows(state, rows)
    S.save_state(args.state, state)
    print(json.dumps({"state_path": args.state, "before": before,
                      "after": len(state["rows"]), "cursor": state["cursor"]},
                     ensure_ascii=False))
    return 0


def cmd_compare(args) -> int:
    old = R.load_json(args.old)
    new = R.load_json(args.new)
    diff = R.compare_reports(old, new)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(diff, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[write] diff JSON -> {out}")
    if args.markdown:
        md = Path(args.markdown)
        md.parent.mkdir(parents=True, exist_ok=True)
        md.write_text(render_diff_markdown(diff), encoding="utf-8")
        print(f"[write] diff Markdown -> {md}")
    if not args.out and not args.markdown:
        json.dump(diff, sys.stdout, ensure_ascii=False, indent=2)
        print()
    print(f"{diff['change_count']} changes")
    return 0


def cmd_view(args) -> int:
    import threading
    from view_server import make_view_server
    rows, devices, policy = _load_inputs(args)
    report = R.build_report(rows, devices, policy, upto_seq=args.upto_seq)
    diff = None
    if args.compare:
        old = R.load_json(args.compare[0])
        new = R.load_json(args.compare[1])
        diff = R.compare_reports(old, new)
    state_meta = {}
    if args.state and Path(args.state).exists():
        st = R.load_json(args.state)
        state_meta = {"state_path": args.state, "cursor": st.get("cursor"),
                      "total_rows": len(st.get("rows", []))}
    server = make_view_server(report, args.port, diff=diff, state_meta=state_meta)
    print(f"复核台已启动：http://127.0.0.1:{server.server_port} （Ctrl-C 停止）", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
    return 0


def cmd_demo(args) -> int:
    """一键生成报告产物、版本比较，并用真实本地 HTTP 验证暂停/恢复。"""
    import threading
    import desk_session as S
    from bench import make_server

    rows = R.load_rows(_default("observations.ndjson"))
    devices = R.load_json(_default("devices.json"))
    policy = R.load_json(_default("policy.json"))
    rep_dir = ROOT / "reports"
    state_dir = ROOT / "states"
    rep_dir.mkdir(exist_ok=True)
    state_dir.mkdir(exist_ok=True)

    current = R.build_report(rows, devices, policy)
    v14 = R.build_report(rows, devices, policy, upto_seq=14)
    (rep_dir / "TR-current.json").write_text(
        json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    (rep_dir / "TR-current.md").write_text(render_markdown(current), encoding="utf-8")
    (rep_dir / "TR-v1-upto14.json").write_text(
        json.dumps(v14, ensure_ascii=False, indent=2), encoding="utf-8")
    (rep_dir / "TR-v1-upto14.md").write_text(render_markdown(v14), encoding="utf-8")
    diff = R.compare_reports(v14, current)
    (rep_dir / "TR-compare-v1-v2.json").write_text(
        json.dumps(diff, ensure_ascii=False, indent=2), encoding="utf-8")
    (rep_dir / "TR-compare-v1-v2.md").write_text(
        render_diff_markdown(diff), encoding="utf-8")

    # 真实 HTTP 往返：先拉一页(limit=8)制造“暂停态”，再恢复拉完。
    paused = state_dir / "desk-paused-at-8.json"
    full = state_dir / "desk-resumed-full.json"
    for p in (paused, full):
        if p.exists():
            p.unlink()
    with make_server(rows, 0) as srv:
        worker = threading.Thread(target=srv.serve_forever, daemon=True)
        worker.start()
        try:
            url = f"http://127.0.0.1:{srv.server_port}"
            s1 = S.pull_pages(paused, url, limit=8, max_pages=1)
            # 用同一暂停状态复制一份做“恢复”，保留暂停证据文件。
            import shutil
            shutil.copyfile(paused, full)
            s2 = S.pull_pages(full, url, limit=8)
        finally:
            srv.shutdown()
            worker.join(timeout=3)
    resumed_report = R.build_report(S.load_state(full)["rows"], devices, policy)
    (rep_dir / "TR-from-http-session.md").write_text(
        render_markdown(resumed_report), encoding="utf-8")
    paused_report = R.build_report(S.load_state(paused)["rows"], devices, policy)
    (rep_dir / "TR-paused-cursor8.json").write_text(
        json.dumps(paused_report, ensure_ascii=False, indent=2), encoding="utf-8")
    (rep_dir / "TR-paused-cursor8.md").write_text(
        render_markdown(paused_report), encoding="utf-8")
    print("[demo] paused page:", json.dumps(s1, ensure_ascii=False))
    print("[demo] resumed pull:", json.dumps(s2, ensure_ascii=False))
    print_summary(current)
    print(f"[demo] artifacts in {rep_dir} and {state_dir}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--devices", help="设备能力 JSON（默认 devices.json）")
    common.add_argument("--policy", help="工况策略 JSON（默认 policy.json）")

    cli = argparse.ArgumentParser(description="多设备对时与工况交验工具", parents=[common])
    sub = cli.add_subparsers(dest="command")

    p_rep = sub.add_parser("report", help="生成完整报告", parents=[common])
    p_rep.add_argument("--scene")
    p_rep.add_argument("--state")
    p_rep.add_argument("--upto-seq", type=int, dest="upto_seq")
    p_rep.add_argument("--out")
    p_rep.add_argument("--markdown")
    p_rep.add_argument("--summary", action="store_true")
    p_rep.set_defaults(func=cmd_report)

    p_phase = sub.add_parser("phase", help="查看单个工况的准备情况", parents=[common])
    p_phase.add_argument("phase_id")
    p_phase.add_argument("--scene")
    p_phase.add_argument("--state")
    p_phase.add_argument("--upto-seq", type=int, dest="upto_seq")
    p_phase.add_argument("--json", action="store_true")
    p_phase.set_defaults(func=cmd_phase)

    p_pull = sub.add_parser("pull", help="从回放 HTTP 端点增量拉取并持久化（可暂停/恢复）")
    p_pull.add_argument("--url", required=True)
    p_pull.add_argument("--state", required=True)
    p_pull.add_argument("--limit", type=int, default=16)
    p_pull.add_argument("--max-pages", type=int, dest="max_pages")
    p_pull.set_defaults(func=cmd_pull)

    p_ing = sub.add_parser("ingest", help="从同格式 NDJSON 导入/合并到会话状态")
    p_ing.add_argument("--scene", required=True)
    p_ing.add_argument("--state", required=True)
    p_ing.set_defaults(func=cmd_ingest)

    p_cmp = sub.add_parser("compare", help="比较前后两版报告 JSON")
    p_cmp.add_argument("old")
    p_cmp.add_argument("new")
    p_cmp.add_argument("--out")
    p_cmp.add_argument("--markdown")
    p_cmp.set_defaults(func=cmd_compare)

    p_demo = sub.add_parser("demo", help="生成全套示例产物并验证 HTTP 暂停/恢复")
    p_demo.set_defaults(func=cmd_demo)

    p_view = sub.add_parser("view", help="启动只读本地复核网页", parents=[common])
    p_view.add_argument("--scene")
    p_view.add_argument("--state")
    p_view.add_argument("--upto-seq", type=int, dest="upto_seq")
    p_view.add_argument("--port", type=int, default=8770)
    p_view.add_argument("--compare", nargs=2, metavar=("OLD", "NEW"))
    p_view.set_defaults(func=cmd_view)
    return cli


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    if argv is None:
        argv = sys.argv[1:]
    if not argv:
        # 无参数 = 当班快速总览，避免打印 argparse 用法到 stderr。
        rows, devices, policy = _load_inputs(argparse.Namespace(
            devices=None, policy=None, state=None, scene=None))
        print_summary(R.build_report(rows, devices, policy))
        print("\n详细记录：python3 analyze.py report --markdown reports/TR-current.md "
              "--out reports/TR-current.json")
        print("单工况准备：python3 analyze.py phase slow")
        return 0
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
