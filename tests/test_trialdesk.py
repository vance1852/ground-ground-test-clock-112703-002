"""对时区间、工况归属、交验准备、引用影响、retag、续传和版本比较的核验。"""

from __future__ import annotations

import json
import threading
import unittest
from pathlib import Path

import reconcile as R
import desk_session as S
from bench import make_server, load_scene

ROOT = Path(__file__).resolve().parent.parent
DEVICES = R.load_json(ROOT / "devices.json")
POLICY = R.load_json(ROOT / "policy.json")


def base_rows():
    return R.load_rows(ROOT / "observations.ndjson")


def report(rows, **kw):
    return R.build_report(rows, DEVICES, POLICY, **kw)


class BaseSceneTimingTest(unittest.TestCase):
    def setUp(self):
        self.rows = base_rows()
        self.rep = report(self.rows)
        self.idx = self.rep["sample_index"]

    def test_key_sample_intervals_match_hand_calculation(self):
        # 双锚点交集（ground err + ppm 漂移），数值是设计好的证据结论。
        cases = {
            "wheel/W0#19": (10175.994, 10184.006),
            "tow/T0#44": (10175.990, 10184.010),
            "wheel/W0#17": (10095.982, 10104.018),
            "wheel/W0#18": (10135.988, 10144.012),
            "wheel/W0#20": (10216.0, 10224.0),
        }
        for c, (lo, hi) in cases.items():
            iv = self.idx[c]["interval_ms"]
            self.assertAlmostEqual(iv[0], lo, delta=0.01, msg=c)
            self.assertAlmostEqual(iv[1], hi, delta=0.01, msg=c)

    def test_supplementary_pulse_narrows_interval(self):
        anchors_early = R.build_anchors(R.rows_until(self.rows, 3))[("wheel", "W0")]
        early = R.tick_interval(258, R.device_caps("wheel", DEVICES), anchors_early)
        self.assertEqual(len(anchors_early), 1)
        self.assertAlmostEqual(early["interval_ms"][0], 10171.973, delta=0.01)
        self.assertAlmostEqual(early["interval_ms"][1], 10188.027, delta=0.01)

        anchors_full = R.build_anchors(self.rows)[("wheel", "W0")]
        full = R.tick_interval(258, R.device_caps("wheel", DEVICES), anchors_full)
        self.assertEqual(len(anchors_full), 2)
        # 新脉冲 s2 收窄且新区间包含于旧区间。
        self.assertGreater(full["interval_ms"][0], early["interval_ms"][0])
        self.assertLess(full["interval_ms"][1], early["interval_ms"][1])
        self.assertGreaterEqual(full["interval_ms"][0], early["interval_ms"][0])
        self.assertLessEqual(full["interval_ms"][1], early["interval_ms"][1])

    def test_handoff_moves_cited_peak_to_loaded(self):
        w19 = self.idx["wheel/W0#19"]
        self.assertEqual(w19["assured_phase"], "loaded")
        self.assertEqual(w19["possible_phases"], ["loaded"])
        t44 = self.idx["tow/T0#44"]
        self.assertEqual(t44["assured_phase"], "loaded")
        loaded = next(p for p in self.rep["phases"] if p["id"] == "loaded")
        joint = loaded["peaks"]["joint_peak"]
        self.assertIsNotNone(joint)
        self.assertEqual(joint["coordinates"]["wheel"], "wheel/W0#19")
        self.assertEqual(joint["coordinates"]["tow"], "tow/T0#44")
        self.assertEqual(joint["values"], {"wheel": 24, "tow": 150})

    def test_original_boundary_had_one_ms_margin(self):
        # 原 slow 结束于 10225；w20 区间上界 10224，恰好仍保证 slow。
        iv = self.idx["wheel/W0#20"]["interval_ms"]
        self.assertLess(iv[1], 10225)
        pol = json.loads(json.dumps(POLICY))
        rep_old = R.build_report(self.rows, DEVICES, pol, upto_seq=14)
        w20 = rep_old["sample_index"]["wheel/W0#20"]
        self.assertEqual(w20["assured_phase"], "slow")
        w19 = rep_old["sample_index"]["wheel/W0#19"]
        self.assertEqual(w19["assured_phase"], "slow")

    def test_w17_t43_only_possible_not_assured(self):
        pair = next(p for p in self.rep["pairs"]
                    if p["a"] == "wheel/W0#17" and p["b"] == "tow/T0#43")
        self.assertLessEqual(pair["min_distance_ms"], 35)
        self.assertTrue(pair["possible"])
        self.assertGreater(pair["max_distance_ms"], 35)
        self.assertFalse(pair["assured"])
        self.assertFalse(pair["confident_merge"])

    def test_return_boundary_samples_keep_both_options(self):
        for c in ("wheel/W1#1", "wheel/W1#5", "tow/T1#1", "tow/T1#5"):
            s = self.idx[c]
            self.assertIsNone(s["assured_phase"], c)
            self.assertIn("return", s["possible_phases"], c)
            self.assertIn(R.OUTSIDE, s["possible_locations"], c)
            self.assertTrue(s["crosses_boundary"], c)
        interior = ["wheel/W1#2", "wheel/W1#3", "wheel/W1#4",
                    "tow/T1#2", "tow/T1#3", "tow/T1#4"]
        for c in interior:
            self.assertEqual(self.idx[c]["assured_phase"], "return", c)
        ret = next(p for p in self.rep["phases"] if p["id"] == "return")
        self.assertEqual(ret["status"], "deliverable_with_holds")
        self.assertEqual(len(ret["confident_pairs"]), 3)
        self.assertIsNone(ret["peaks"]["joint_peak"])
        self.assertTrue(ret["awaiting"])

    def test_phase_verdicts(self):
        status = {p["id"]: p["status"] for p in self.rep["phases"]}
        # slow 自身资料齐全（deliverable=True），但 TR-9 的 slow 峰值结论被
        # 新证据推翻、需换发，因此状态保留为 deliverable_with_holds。
        self.assertEqual(status["slow"], "deliverable_with_holds")
        slow = next(p for p in self.rep["phases"] if p["id"] == "slow")
        self.assertTrue(slow["deliverable"])
        self.assertIn("citation_needs_reverification", [h["code"] for h in slow["holds"]])
        self.assertEqual([c["draft"] for c in slow["citation_refs"]], ["TR-9"])
        self.assertEqual(status["loaded"], "deliverable")
        self.assertEqual(status["return"], "deliverable_with_holds")
        self.assertEqual(slow["peaks"]["joint_peak"]["coordinates"]["wheel"], "wheel/W0#18")
        self.assertEqual(slow["peaks"]["joint_peak"]["coordinates"]["tow"], "tow/T0#43")

    def test_citation_tr9_frozen_then_valid_now_affected(self):
        cit = self.rep["citations"][0]
        self.assertEqual(cit["draft"], "TR-9")
        self.assertEqual(cit["status"], "affected")
        self.assertTrue(cit["needs_reverification"])
        self.assertIn(15, cit["trigger_evidence_seqs"])  # handoff
        for seq in (7, 8, 9):                            # s2 ground/syncs
            self.assertIn(seq, cit["trigger_evidence_seqs"])
        basis = cit["basis_frozen_at_citation"]
        self.assertEqual(basis["cutoff_seq"], 3)
        self.assertTrue(basis["geometric_basis_supported_cited_phase"])
        self.assertTrue(basis["assured_pair_at_citation"])
        w19 = basis["sources"]["wheel"]
        self.assertAlmostEqual(w19["interval_ms_at_citation_anchors"][0], 10171.973, delta=0.01)
        self.assertEqual(w19["assured_phase_under_schedule_then"], "slow")
        # 诚实标注 batch 映射在 issue 之后才进回放流。
        self.assertFalse(w19["channel_mapping_in_stream_before_issue"])
        self.assertEqual(w19["channel_mapping_seqs"], [5])

    def test_retag_moves_packet_and_reports_impact(self):
        impact = self.rep["retag_impacts"][0]
        self.assertEqual(impact["packet"], "w-77")
        self.assertEqual(impact["coordinate_before"], "wheel/W1#21")
        self.assertEqual(impact["coordinate_after"], "wheel/W0#21")
        self.assertEqual(impact["new_possible_phases"], ["loaded"])
        self.assertIn("loaded", impact["phases_to_reverify"])
        w21 = self.idx["wheel/W0#21"]
        self.assertEqual(w21["value"], 16)
        self.assertTrue(w21["provenance"][0]["retagged"])
        # 网关到达时刻绝不参与时间区间。
        self.assertTrue(all("arrived_ms" in d for d in w21["provenance"]))

    def test_close_over_declaration_visible_before_late_batch(self):
        early = report(self.rows, upto_seq=10)
        cc = next(c for c in early["close_checks"] if c["boot"] == "W0")
        self.assertFalse(cc["complete"])
        self.assertEqual(cc["missing_sample_numbers"], [21])
        self.assertTrue(any("21" in a for a in cc["await"]))
        # 全量 + retag 后 close 被真实样本补齐。
        cc_full = next(c for c in self.rep["close_checks"] if c["boot"] == "W0")
        self.assertTrue(cc_full["complete"])
        self.assertEqual(cc_full["missing_sample_numbers"], [])

    def test_report_is_json_serializable(self):
        json.dumps(self.rep, ensure_ascii=False)

    def test_resolve_tick_high_level_api(self):
        out = R.resolve_tick(self.rows, DEVICES, POLICY, "wheel", "W0", 258)  # W0#19 tick
        self.assertEqual(out["interval_ms"], [10175.994, 10184.006])
        self.assertEqual(out["assured_phase"], "loaded")
        # 只给引用前证据时，同一 tick 只能得到宽区间并落在 slow（原边界）。
        early = R.resolve_tick(self.rows, DEVICES, POLICY, "wheel", "W0", 258, upto_seq=3)
        self.assertEqual(early["interval_ms"], [10171.973, 10188.027])
        self.assertEqual(early["assured_phase"], "slow")


class IncrementalSessionTest(unittest.TestCase):
    def test_pause_and_resume_over_http(self):
        rows = load_scene()
        import tempfile
        with make_server(rows, 0) as srv:
            worker = threading.Thread(target=srv.serve_forever, daemon=True)
            worker.start()
            try:
                url = f"http://127.0.0.1:{srv.server_port}"
                with tempfile.TemporaryDirectory() as td:
                    paused = Path(td) / "paused.json"
                    full = Path(td) / "full.json"
                    s1 = S.pull_pages(paused, url, limit=8, max_pages=1)
                    self.assertEqual((s1["cursor"], s1["total_rows"]), (8, 8))
                    state = S.load_state(paused)
                    self.assertEqual(state["cursor"], 8)
                    # 复制暂停态，模拟换个时间/进程恢复。
                    full.write_text(paused.read_text(encoding="utf-8"), encoding="utf-8")
                    s2 = S.pull_pages(full, url, limit=8)
                    self.assertTrue(s2["caught_up"])
                    self.assertEqual((s2["cursor"], s2["total_rows"]), (24, 24))
                    resumed = S.load_state(full)
                    rep_http = R.build_report(resumed["rows"], DEVICES, POLICY)
                    rep_file = R.build_report(rows, DEVICES, POLICY)
                    self.assertEqual(rep_http["verdicts"], rep_file["verdicts"])
                    self.assertEqual(
                        rep_http["sample_index"]["wheel/W0#19"]["interval_ms"],
                        rep_file["sample_index"]["wheel/W0#19"]["interval_ms"],
                    )
                    # 重复拉取幂等：再拉一次不增加行。
                    s3 = S.pull_pages(full, url, limit=8)
                    self.assertEqual(s3["new_events"], 0)
                    self.assertEqual(s3["total_rows"], 24)
            finally:
                srv.shutdown()
                worker.join(timeout=3)
                srv.server_close()


def mini_policy(**over):
    p = {"reference_unit": "ms", "pair_tolerance_ms": 35,
         "required": ["wheel"], "phases": [{"id": "p", "start": 1000, "end": 2000}]}
    p.update(over)
    return p


WHEEL = {"wheel": {"tick_mod": 256, "period_ms": 10, "ppm": 0, "gap_ticks": 20}}


class SyntheticEvidenceTest(unittest.TestCase):
    def test_counter_rollover_unwraps_between_anchors(self):
        rows = [
            {"seq": 1, "device": "hub", "kind": "ground", "pulse": "a", "at_ms": 1000, "err_ms": 0},
            {"seq": 2, "device": "wheel", "kind": "sync", "boot": "W0", "tick": 250, "pulse": "a"},
            {"seq": 3, "device": "hub", "kind": "ground", "pulse": "b", "at_ms": 1300, "err_ms": 0},
            {"seq": 4, "device": "wheel", "kind": "sync", "boot": "W0", "tick": 24, "pulse": "b"},
            {"seq": 5, "device": "wheel", "kind": "batch", "boot": "W0",
             "tick": 252, "first": 1, "step_ticks": 4, "values": [1, 2]},
        ]
        rep = R.build_report(rows, WHEEL, mini_policy())
        self.assertEqual(rep["sample_index"]["wheel/W0#1"]["interval_ms"], [1020.0, 1020.0])
        self.assertEqual(rep["sample_index"]["wheel/W0#2"]["interval_ms"], [1060.0, 1060.0])
        self.assertEqual(rep["sample_index"]["wheel/W0#2"]["assured_phase"], "p")

    def test_reboot_same_tick_is_isolated_by_boot(self):
        rows = [
            {"seq": 1, "device": "hub", "kind": "ground", "pulse": "a", "at_ms": 1000, "err_ms": 0},
            {"seq": 2, "device": "wheel", "kind": "sync", "boot": "W0", "tick": 6, "pulse": "a"},
            {"seq": 3, "device": "wheel", "kind": "reboot", "boot": "W1", "tick": 6},
            {"seq": 4, "device": "hub", "kind": "ground", "pulse": "b", "at_ms": 9000, "err_ms": 0},
            {"seq": 5, "device": "wheel", "kind": "sync", "boot": "W1", "tick": 6, "pulse": "b"},
            {"seq": 6, "device": "wheel", "kind": "batch", "boot": "W1",
             "tick": 6, "first": 1, "step_ticks": 5, "values": [7]},
        ]
        pol = mini_policy(phases=[{"id": "p", "start": 8900, "end": 9100}])
        rep = R.build_report(rows, WHEEL, pol)
        s = rep["sample_index"]["wheel/W1#1"]
        self.assertEqual(s["interval_ms"], [9000.0, 9000.0])
        self.assertEqual(s["assured_phase"], "p")
        self.assertEqual(rep["clocks"]["wheel/W0"]["anchor_count"], 1)
        self.assertEqual(rep["clocks"]["wheel/W1"]["anchor_count"], 1)

    def test_unanchored_boot_awaits_sync_material(self):
        rows = [
            {"seq": 1, "device": "wheel", "kind": "batch", "boot": "W9",
             "tick": 0, "first": 1, "step_ticks": 5, "values": [1]},
        ]
        rep = R.build_report(rows, WHEEL, mini_policy())
        s = rep["sample_index"]["wheel/W9#1"]
        self.assertEqual(s["interval_status"], "unanchored")
        self.assertTrue(any(w["code"] == "boot_unanchored" for w in rep["waiting"]))
        phase = rep["phases"][0]
        self.assertFalse(phase["deliverable"])

    def test_sync_without_ground_is_dangling_evidence(self):
        rows = [
            {"seq": 1, "device": "wheel", "kind": "sync", "boot": "W0", "tick": 1, "pulse": "ghost"},
        ]
        rep = R.build_report(rows, WHEEL, mini_policy())
        self.assertTrue(any(w["code"] == "sync_without_ground" for w in rep["waiting"]))

    def test_numbering_gap_detected(self):
        rows = [
            {"seq": 1, "device": "wheel", "kind": "batch", "boot": "W0",
             "tick": 0, "first": 1, "step_ticks": 5, "values": [1, 2]},
            {"seq": 2, "device": "wheel", "kind": "batch", "boot": "W0",
             "tick": 15, "first": 4, "step_ticks": 5, "values": [4]},
        ]
        rep = R.build_report(rows, WHEEL, mini_policy())
        cont = rep["continuity"]["wheel/W0"]
        self.assertEqual(len(cont["gaps"]), 1)
        self.assertEqual(cont["gaps"][0]["missing_numbers"], [3])
        self.assertIn("sample_number_jump", cont["gaps"][0]["reasons"])
        self.assertEqual(len(cont["runs"]), 2)

    def test_tick_jump_over_gap_limit_detected(self):
        rows = [
            {"seq": 1, "device": "wheel", "kind": "batch", "boot": "W0",
             "tick": 0, "first": 1, "step_ticks": 5, "values": [1]},
            {"seq": 2, "device": "wheel", "kind": "batch", "boot": "W0",
             "tick": 100, "first": 2, "step_ticks": 5, "values": [2]},
        ]
        rep = R.build_report(rows, WHEEL, mini_policy())
        gap = rep["continuity"]["wheel/W0"]["gaps"][0]
        self.assertIn("tick_gap_over_limit", gap["reasons"])
        self.assertEqual(gap["delta_ticks"], 100.0)

    def test_anchor_intersection_empty_is_conflict(self):
        rows = [
            {"seq": 1, "device": "hub", "kind": "ground", "pulse": "a", "at_ms": 1000, "err_ms": 0},
            {"seq": 2, "device": "wheel", "kind": "sync", "boot": "W0", "tick": 0, "pulse": "a"},
            {"seq": 3, "device": "hub", "kind": "ground", "pulse": "b", "at_ms": 2200, "err_ms": 0},
            {"seq": 4, "device": "wheel", "kind": "sync", "boot": "W0", "tick": 100, "pulse": "b"},
            {"seq": 5, "device": "wheel", "kind": "batch", "boot": "W0",
             "tick": 50, "first": 1, "step_ticks": 5, "values": [9]},
        ]
        rep = R.build_report(rows, WHEEL, mini_policy())
        # a: 1000 + 50*10 = 1500；b: 2200 - 50*10 = 1700，零误差下交集为空。
        self.assertEqual(rep["sample_index"]["wheel/W0#1"]["interval_status"], "conflict")

    def test_interval_straddling_boundary_keeps_uncertainty_no_midpoint(self):
        rows = [
            {"seq": 1, "device": "hub", "kind": "ground", "pulse": "a", "at_ms": 1000, "err_ms": 10},
            {"seq": 2, "device": "wheel", "kind": "sync", "boot": "W0", "tick": 0, "pulse": "a"},
            {"seq": 3, "device": "wheel", "kind": "batch", "boot": "W0",
             "tick": 0, "first": 1, "step_ticks": 5, "values": [3]},
        ]
        rep = R.build_report(rows, WHEEL, mini_policy())  # phase starts exactly 1000
        s = rep["sample_index"]["wheel/W0#1"]
        self.assertEqual(s["interval_ms"], [990.0, 1010.0])
        self.assertIsNone(s["assured_phase"])
        self.assertIn("p", s["possible_phases"])
        self.assertIn(R.OUTSIDE, s["possible_locations"])

    def test_left_closed_right_open_boundary_point_goes_right(self):
        phases = [
            {"id": "slow", "start": 100, "end": 200},
            {"id": "loaded", "start": 200, "end": 300},
        ]
        pol = mini_policy(phases=phases)
        rows = [
            {"seq": 1, "device": "hub", "kind": "ground", "pulse": "a", "at_ms": 200, "err_ms": 0},
            {"seq": 2, "device": "wheel", "kind": "sync", "boot": "W0", "tick": 0, "pulse": "a"},
            {"seq": 3, "device": "wheel", "kind": "batch", "boot": "W0",
             "tick": 0, "first": 1, "step_ticks": 5, "values": [3]},
        ]
        rep = R.build_report(rows, WHEEL, pol)
        s = rep["sample_index"]["wheel/W0#1"]
        self.assertEqual(s["interval_ms"], [200.0, 200.0])
        self.assertEqual(s["assured_phase"], "loaded")
        self.assertEqual(s["possible_phases"], ["loaded"])


class RetagCitationImpactTest(unittest.TestCase):
    def test_issue_citing_wrong_boot_coordinate_is_flagged(self):
        rows = [
            {"seq": 1, "device": "hub", "kind": "ground", "pulse": "s1", "at_ms": 1000, "err_ms": 0},
            {"seq": 2, "device": "wheel", "kind": "sync", "boot": "W0", "tick": 100, "pulse": "s1"},
            {"seq": 3, "device": "wheel", "kind": "batch", "boot": "W1", "packet": "p1",
             "tick": 50, "first": 1, "step_ticks": 5, "values": [42]},
            {"seq": 4, "device": "dispatch", "kind": "issue", "draft": "TR-X",
             "phase": "p", "sources": {"wheel": {"boot": "W1", "sample": 1}}},
            {"seq": 5, "device": "wheel", "kind": "retag", "packet": "p1",
             "from_boot": "W1", "to_boot": "W0", "refs": [3]},
        ]
        pol = mini_policy(phases=[{"id": "p", "start": 400, "end": 700}])
        rep = R.build_report(rows, WHEEL, pol)
        cit = next(c for c in rep["citations"] if c["draft"] == "TR-X")
        self.assertEqual(cit["status"], "affected")
        st = cit["current_source_status"][0]
        self.assertEqual(st["status"], "source_retagged")
        self.assertEqual(st["coordinate_before"], "wheel/W1#1")
        self.assertEqual(st["new_coordinate"], "wheel/W0#1")
        self.assertIn(5, cit["trigger_evidence_seqs"])
        # 更正后样本在 W0 轴上可定位（tick50 比锚点 tick100 早 50 tick*10ms=500ms）。
        self.assertEqual(rep["sample_index"]["wheel/W0#1"]["interval_ms"], [500.0, 500.0])
        impact = rep["retag_impacts"][0]
        self.assertIn("TR-X", impact["citations_affected"])

    def test_retag_targeted_by_replay_seq_without_packet_id(self):
        rows = [
            {"seq": 1, "device": "hub", "kind": "ground", "pulse": "s1", "at_ms": 1000, "err_ms": 0},
            {"seq": 2, "device": "wheel", "kind": "sync", "boot": "W0", "tick": 100, "pulse": "s1"},
            {"seq": 3, "device": "wheel", "kind": "batch", "boot": "W1",
             "tick": 50, "first": 7, "step_ticks": 5, "values": [42]},
            {"seq": 4, "device": "wheel", "kind": "retag", "packet_seq": 3,
             "from_boot": "W1", "to_boot": "W0"},
        ]
        pol = mini_policy(phases=[{"id": "p", "start": 400, "end": 700}])
        rep = R.build_report(rows, WHEEL, pol)
        self.assertIn("wheel/W0#7", rep["sample_index"])
        self.assertNotIn("wheel/W1#7", rep["sample_index"])
        impact = rep["retag_impacts"][0]
        self.assertEqual(impact["coordinate_before"], "wheel/W1#7")
        self.assertEqual(impact["coordinate_after"], "wheel/W0#7")
        self.assertEqual(impact["packet_seq"], 3)


class ViewServerTest(unittest.TestCase):
    def test_view_endpoints(self):
        import json as _json
        from urllib.request import urlopen
        from view_server import make_view_server
        rows = base_rows()
        rep = R.build_report(rows, DEVICES, POLICY)
        diff = R.compare_reports(R.build_report(rows, DEVICES, POLICY, upto_seq=14), rep)
        server = make_view_server(rep, 0, diff=diff, state_meta={"cursor": 24, "total_rows": 24})
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}"
            with urlopen(url + "/api/state", timeout=4) as r:
                self.assertEqual(_json.load(r)["cursor"], 24)
            with urlopen(url + "/api/diff", timeout=4) as r:
                self.assertGreater(_json.load(r)["change_count"], 0)
            with urlopen(url + "/api/report", timeout=4) as r:
                self.assertEqual(len(_json.load(r)["phases"]), 3)
            with urlopen(url + "/", timeout=4) as r:
                html = r.read().decode("utf-8")
                self.assertIn("工况准备", html)
                self.assertIn("/api/report", html)
        finally:
            server.shutdown()
            worker.join(timeout=3)
            server.server_close()


class CompareAndCliTest(unittest.TestCase):
    def test_compare_v1_to_full_locates_provenance(self):
        rows = base_rows()
        old = R.build_report(rows, DEVICES, POLICY, upto_seq=14)
        new = R.build_report(rows, DEVICES, POLICY)
        diff = R.compare_reports(old, new)
        kinds = {}
        for ch in diff["changes"]:
            kinds.setdefault(ch["kind"], []).append(ch)
        self.assertIn("citation_impact", kinds)
        cit_change = kinds["citation_impact"][0]
        self.assertEqual(cit_change["before"], "upheld")
        self.assertEqual(cit_change["after"], "affected")
        self.assertTrue(any("wheel/W0#19" in p for p in cit_change["provenance"]))
        self.assertIn("retag", kinds)
        self.assertIn("sample_added", kinds)
        added_coords = {ch["coordinate"] for ch in kinds["sample_added"]}
        self.assertIn("wheel/W0#21", added_coords)
        self.assertIn("wheel/W1#4", added_coords)
        # return 从 blocked（s3 锚点未到）变为 deliverable_with_holds。
        st = next(ch for ch in kinds["phase_status"] if ch.get("phase") == "return")
        self.assertEqual(st["before"], "blocked")
        self.assertEqual(st["after"], "deliverable_with_holds")
        json.dumps(diff, ensure_ascii=False)

    def test_cli_phase_json(self):
        import subprocess
        import sys
        proc = subprocess.run(
            [sys.executable, str(ROOT / "analyze.py"), "phase", "loaded", "--json"],
            cwd=ROOT, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["id"], "loaded")
        self.assertEqual(data["peaks"]["joint_peak"]["coordinates"]["tow"], "tow/T0#44")


if __name__ == "__main__":
    unittest.main()
