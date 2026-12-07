"""整條管線的離線測試：不連網，用合成歷史跑完 scan.py 並檢查判定。

  python3 -m unittest discover -s tests -v
"""

import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.join(BASE_DIR, "tests"))

import scan  # noqa: E402
from fixtures import CALM, STRESS, write_history  # noqa: E402
from lrconsole import diff as diff_mod  # noqa: E402
from lrconsole import evaluate as evaluate_mod  # noqa: E402
from lrconsole.expr import ExprError, comparison_terms, evaluate, evaluate_value  # noqa: E402
from lrconsole.fetch import FetchResult, Fetcher  # noqa: E402
from lrconsole.history import load_history, save_history  # noqa: E402
from lrconsole.series import Series, build_metrics  # noqa: E402


class _Validator(HTMLParser):
    """確認產出的 HTML 標籤有收好（漏一個 </div> 版面就毀了）。"""

    VOID = {"meta", "br", "hr", "img", "input", "link", "source"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.errors = []

    def handle_starttag(self, tag, attrs):
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if not self.stack:
            self.errors.append("多出來的 </%s>" % tag)
        elif self.stack[-1] != tag:
            self.errors.append("標籤交錯：期待 </%s>，實際 </%s>" % (self.stack[-1], tag))
            if tag in self.stack:
                while self.stack and self.stack.pop() != tag:
                    pass
        else:
            self.stack.pop()


def run_scan(tmp, scenario, extra_args=()):
    data_dir = os.path.join(tmp, "data")
    out_dir = os.path.join(tmp, "reports")
    write_history(os.path.join(data_dir, "history.csv"), scenario)
    code = scan.main([
        "--config-dir", os.path.join(BASE_DIR, "config"),
        "--data-dir", data_dir,
        "--out-dir", out_dir,
        "--no-fetch", "--notify", "never", "--quiet",
        *extra_args,
    ])
    with open(os.path.join(out_dir, "latest.json"), encoding="utf-8") as handle:
        snapshot = json.load(handle)
    return code, snapshot, out_dir


class ExprTests(unittest.TestCase):
    def test_basic(self):
        self.assertIs(evaluate("a > 3", {"a": 5}), True)
        self.assertIs(evaluate("a > 3", {"a": 1}), False)
        self.assertEqual(evaluate_value("(a - b) * 100", {"a": 3.57, "b": 3.65}),
                         (3.57 - 3.65) * 100)

    def test_unknown_propagates(self):
        # 缺資料必須是 unknown，不能被當成 False——否則抓不到的指標會
        # 靜靜地變成「沒問題」。
        self.assertIsNone(evaluate("a > 3", {}))
        self.assertIsNone(evaluate("a > 3", {"a": None}))
        self.assertIsNone(evaluate("a > 3 or b > 3", {"a": 1}))
        self.assertIsNone(evaluate("a > 3 and b > 3", {"a": 99, "b": None}))

    def test_rejects_dangerous_syntax(self):
        for bad in ("__import__('os').system('ls')", "open('x')", "[1,2,3]", "a.b"):
            with self.assertRaises(ExprError):
                evaluate(bad, {"a": 1})


class SeriesTests(unittest.TestCase):
    def setUp(self):
        self.series = Series([("2026-07-%02d" % d, float(v))
                              for d, v in zip(range(1, 11), [10, 11, 12, 11, 10, 9, 12, 13, 14, 12])])

    def test_changes(self):
        self.assertEqual(self.series.latest(), 12.0)
        self.assertEqual(self.series.change(1), -2.0)
        self.assertAlmostEqual(self.series.pct_change(1), -100 * 2 / 14)
        self.assertAlmostEqual(self.series.drawdown(60), 100 * (12 / 14 - 1))

    def test_streaks(self):
        positive = Series([("2026-07-0%d" % d, v) for d, v in zip(range(1, 6), [-1, -1, 2, 3, 4])])
        self.assertEqual(positive.positive_streak(), 3)
        self.assertEqual(Series().positive_streak(), 0)

    def test_empty_series_metrics_are_none(self):
        metrics = build_metrics({"x": Series()}, {"x": ""})
        self.assertIsNone(metrics["x"])
        self.assertIsNone(metrics["x_pos_streak"], "空序列的 streak 必須是 None")
        self.assertIsNone(metrics["x_d1"])

    def test_bps_variants_for_percent_units(self):
        series = Series([("2026-07-01", 4.50), ("2026-07-02", 4.62)])
        metrics = build_metrics({"y30": series}, {"y30": "%"})
        self.assertAlmostEqual(metrics["y30_d1_bps"], 12.0, places=6)


class HistoryTests(unittest.TestCase):
    def test_round_trip_and_merge(self):
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "history.csv")
            original = {"a": Series([("2026-07-01", 1.5), ("2026-07-02", 2.5)])}
            save_history(path, original)
            loaded = load_history(path)
            self.assertEqual(loaded["a"].points, original["a"].points)

            merged = loaded["a"].merged_with(Series([("2026-07-02", 9.9), ("2026-07-03", 3.0)]))
            self.assertEqual(merged.points,
                             [("2026-07-01", 1.5), ("2026-07-02", 9.9), ("2026-07-03", 3.0)])
        finally:
            shutil.rmtree(tmp)


class CalmScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.code, cls.snapshot, cls.out_dir = run_scan(cls.tmp, CALM)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_exit_code_clean(self):
        self.assertEqual(self.code, 0, "平靜情境不該有引信觸發或資料缺口")

    def test_level_one(self):
        self.assertEqual(self.snapshot["level"], 1)
        self.assertIn("沒有流動性危機", self.snapshot["verdict"]["headline"])

    def test_no_tripwires(self):
        fired = [w["id"] for w in self.snapshot["tripwires"] if w["state"] is True]
        self.assertEqual(fired, [])
        unknown = [w["id"] for w in self.snapshot["tripwires"] if w["state"] is None]
        self.assertEqual(unknown, [], "資料齊全時不該有無法判定的引信")

    def test_derived_series_computed(self):
        by_key = {i["key"]: i for i in self.snapshot["indicators"]}
        self.assertAlmostEqual(by_key["sofr_iorb"]["value"], -8.0, delta=0.5)
        self.assertIsNotNone(by_key["slope_2s30s"]["value"])
        self.assertIsNotNone(by_key["net_liquidity"]["value"])
        self.assertIsNotNone(by_key["hy_ig"]["value"])
        self.assertIsNotNone(by_key["payrolls"]["value"])

    def test_tier_lights_green(self):
        self.assertEqual(self.snapshot["tiers"]["1"]["status"], "ok")
        self.assertEqual(self.snapshot["tiers"]["2"]["status"], "ok")

    def test_html_is_well_formed(self):
        with open(os.path.join(self.out_dir, "index.html"), encoding="utf-8") as handle:
            html_text = handle.read()
        validator = _Validator()
        validator.feed(html_text)
        self.assertEqual(validator.errors, [])
        self.assertEqual(validator.stack, [], "有標籤沒收：%s" % validator.stack)
        self.assertNotIn("%s", html_text, "樣板留下未替換的佔位符")
        self.assertIn("系統壓力盤", html_text)
        self.assertIn("SOFR − IORB", html_text)

    def test_markdown_summary_written(self):
        names = os.listdir(self.out_dir)
        self.assertTrue(any(n.startswith("summary-") and n.endswith(".md") for n in names))


class StressScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.code, cls.snapshot, cls.out_dir = run_scan(cls.tmp, STRESS)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_exit_code_flags_tripwire(self):
        self.assertEqual(self.code, scan.EXIT_TRIPWIRE)

    def test_ladder_reaches_funding_crisis(self):
        self.assertEqual(self.snapshot["level"], 4)
        here = [r for r in self.snapshot["ladder"] if r["here"]]
        self.assertEqual(len(here), 1)
        self.assertEqual(here[0]["level"], 4)

    def test_expected_tripwires(self):
        fired = {w["id"] for w in self.snapshot["tripwires"] if w["state"] is True}
        self.assertEqual(
            fired,
            {"hy_350", "sofr_flip", "jpy_spike", "long_end_jump", "vol_regime",
             "yield_up_dollar_down"})

    def test_sofr_streak_drives_funding_chain(self):
        by_id = {c["id"]: c for c in self.snapshot["chains"]}
        chain_d = by_id["D"]
        self.assertEqual(chain_d["live"], 5, "縮表→水管鏈應該全線點亮")
        self.assertEqual(chain_d["state"], "CRITICAL")

    def test_carry_chain_starts_moving(self):
        by_id = {c["id"]: c for c in self.snapshot["chains"]}
        labels = {n["label"]: n["state"] for n in by_id["B"]["nodes"]}
        self.assertEqual(labels["日圓急升"], "live", "單日 −3% 應該點亮節點 02")

    def test_crowding_reflects_data(self):
        by_title = {c["title"]: c for c in self.snapshot["crowding"]}
        self.assertEqual(by_title["公債基差交易"]["level"], "press")
        self.assertEqual(by_title["銀行 AFS／HTM 債券帳"]["level"], "press")

    def test_html_well_formed(self):
        with open(os.path.join(self.out_dir, "index.html"), encoding="utf-8") as handle:
            html_text = handle.read()
        validator = _Validator()
        validator.feed(html_text)
        self.assertEqual(validator.errors, [])
        self.assertIn("已觸發", html_text)


class DiffTests(unittest.TestCase):
    def test_escalation_is_reported(self):
        tmp = tempfile.mkdtemp()
        try:
            run_scan(tmp, CALM)
            _, snapshot, out_dir = run_scan(tmp, STRESS)
            with open(os.path.join(out_dir, "summary-%s.md" % snapshot["scan_time"][:10]),
                      encoding="utf-8") as handle:
                summary = handle.read()
            self.assertIn("升級階梯升級", summary)
            self.assertIn("引信觸發", summary)
            self.assertIn("HY OAS", summary)
        finally:
            shutil.rmtree(tmp)

    def test_first_run_has_baseline_note(self):
        tmp = tempfile.mkdtemp()
        try:
            _, snapshot, out_dir = run_scan(tmp, CALM)
            with open(os.path.join(out_dir, "summary-%s.md" % snapshot["scan_time"][:10]),
                      encoding="utf-8") as handle:
                self.assertIn("第一份基準", handle.read())
        finally:
            shutil.rmtree(tmp)


class MissingDataTests(unittest.TestCase):
    def test_missing_series_yields_unknown_not_ok(self):
        """抓不到 SOFR 時，水管引信必須是「無法判定」而不是「未觸發」。"""
        tmp = tempfile.mkdtemp()
        try:
            data_dir = os.path.join(tmp, "data")
            path = write_history(os.path.join(data_dir, "history.csv"), CALM)
            with open(path, encoding="utf-8") as handle:
                rows = [line for line in handle if ",sofr," not in line]
            with open(path, "w", encoding="utf-8") as handle:
                handle.writelines(rows)

            code = scan.main([
                "--config-dir", os.path.join(BASE_DIR, "config"),
                "--data-dir", data_dir,
                "--out-dir", os.path.join(tmp, "reports"),
                "--no-fetch", "--notify", "never", "--quiet",
            ])
            self.assertEqual(code, scan.EXIT_DATA_GAP,
                             "缺了指標卻回報一切正常，是最不該有的離開碼")
            with open(os.path.join(tmp, "reports", "latest.json"), encoding="utf-8") as handle:
                snapshot = json.load(handle)
            self.assertTrue(any("SOFR" in n for n in snapshot["data_notes"]),
                            "缺口要寫進報表的 data_notes：%s" % snapshot["data_notes"])
            by_id = {w["id"]: w for w in snapshot["tripwires"]}
            self.assertIsNone(by_id["sofr_flip"]["state"])
            by_key = {i["key"]: i for i in snapshot["indicators"]}
            self.assertEqual(by_key["sofr_iorb"]["status"], "unknown")
            self.assertIn("未取得資料", snapshot["verdict"]["paragraphs"][0])
        finally:
            shutil.rmtree(tmp)


class FetchParsingTests(unittest.TestCase):
    """解析邏輯的離線測試：把 HTTP 換掉，只驗欄位怎麼被讀出來。"""

    def _fetcher(self, response):
        fetcher = Fetcher(cache_dir=None, offline=False)
        fetcher._get = lambda url, cache_name: (response, False)  # noqa: SLF001
        return fetcher

    def test_fred_csv(self):
        csv_text = ("observation_date,BAMLH0A0HYM2\n"
                    "2026-07-21,2.69\n"
                    "2026-07-22,.\n"
                    "2026-07-23,2.77\n")
        result = self._fetcher(csv_text).fetch(
            "hy_oas", {"provider": "fred", "id": "BAMLH0A0HYM2", "scale": 100})
        self.assertTrue(result.ok)
        self.assertEqual(result.series.points,
                         [("2026-07-21", 269.0), ("2026-07-23", 277.0)],
                         "缺值的 '.' 要被跳過，scale 要套用")

    def test_yahoo_chart(self):
        payload = json.dumps({"chart": {"error": None, "result": [{
            "timestamp": [1785283200, 1785369600],
            "indicators": {"quote": [{"close": [18.5, None]}]},
        }]}})
        result = self._fetcher(payload).fetch("vix", {"provider": "yahoo", "id": "^VIX"})
        self.assertTrue(result.ok)
        self.assertEqual(len(result.series), 1, "close 為 null 的交易日要跳過")
        self.assertEqual(result.series.latest(), 18.5)

    def test_yahoo_reports_error(self):
        payload = json.dumps({"chart": {"error": {"code": "Not Found"}, "result": None}})
        result = self._fetcher(payload).fetch("vix", {"provider": "yahoo", "id": "^NOPE"})
        self.assertFalse(result.ok)

    def test_nyfed_repo_sums_and_backfills_zero(self):
        payload = json.dumps({"repo": {"operations": [
            {"operationDate": "2026-07-29", "totalAmtAccepted": "20,000,000,000"},
            {"operationDate": "2026-07-29", "totalAmtAccepted": 5000000000},
            {"operationDate": "2026-07-31", "totalAmtAccepted": 0},
        ]}})
        result = self._fetcher(payload).fetch("srf", {"provider": "nyfed_repo", "id": "srf"})
        self.assertTrue(result.ok)
        points = dict(result.series.points)
        self.assertAlmostEqual(points["2026-07-29"], 25.0, msg="同日多筆要加總，單位換成 $B")
        self.assertEqual(points["2026-07-30"], 0.0, "沒有操作的營業日要補零")

    def test_future_dated_points_are_dropped(self):
        """FRED 的 IORB 會往前補到當期結尾，未來日期不能進序列。"""
        future = (datetime.now(timezone.utc) + timedelta(days=5)).strftime("%Y-%m-%d")
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        csv_text = "observation_date,IORB\n2026-01-02,3.65\n%s,3.65\n%s,3.65\n" % (today, future)
        result = self._fetcher(csv_text).fetch("iorb", {"provider": "fred", "id": "IORB"})
        self.assertTrue(result.ok)
        self.assertEqual(result.series.latest_date(), today)

    def test_unknown_shape_fails_cleanly(self):
        result = self._fetcher(json.dumps({"whatever": 1})).fetch(
            "srf", {"provider": "nyfed_repo", "id": "srf"})
        self.assertFalse(result.ok)
        self.assertIn("operations", result.detail)


class PublicPageTests(unittest.TestCase):
    """公開版總覽頁：給沒讀過原始文件的人看的那一頁。"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.code, cls.snapshot, cls.out_dir = run_scan(cls.tmp, STRESS)
        with open(os.path.join(cls.out_dir, "index.html"), encoding="utf-8") as handle:
            cls.html = handle.read()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_both_pages_written(self):
        names = os.listdir(self.out_dir)
        for expected in ("index.html", "console.html", "series.json", "latest.json"):
            self.assertIn(expected, names)

    def test_html_is_well_formed(self):
        validator = _Validator()
        validator.feed(self.html)
        self.assertEqual(validator.errors, [])
        self.assertEqual(validator.stack, [])

    def test_bootstrap_data_is_parseable(self):
        """fetch 失敗時（file:// 或離線）頁面靠這份內嵌資料，不能是壞的 JSON。"""
        for marker in ('id="boot-snapshot"', 'id="boot-series"'):
            start = self.html.index(marker)
            start = self.html.index(">", start) + 1
            end = self.html.index("</script>", start)
            payload = json.loads(self.html[start:end].replace("<\\/", "</"))
            self.assertTrue(payload)

    def test_series_payload_shape(self):
        with open(os.path.join(self.out_dir, "series.json"), encoding="utf-8") as handle:
            series = json.load(handle)
        for key in ("sofr_iorb", "hy_oas", "y30", "vix"):
            self.assertIn(key, series)
            self.assertEqual(len(series[key]["dates"]), len(series[key]["values"]))
            self.assertLessEqual(len(series[key]["values"]), 180)

    def test_severity_is_encoded_beyond_colour(self):
        """警示與明確壓力在紅綠色盲下幾乎同色，嚴重度必須另有通道。"""
        by_key = {i["key"]: i for i in self.snapshot["indicators"]}
        self.assertEqual(by_key["y30"]["severity"], 4)
        self.assertEqual(by_key["usdjpy"]["severity"], 0, "沒有閾值帶的指標不給嚴重度")
        self.assertIn('aria-label="嚴重度', self.html)
        self.assertIn("sev s", self.html)

    def test_distance_to_threshold_present(self):
        by_key = {i["key"]: i for i in self.snapshot["indicators"]}
        self.assertIn("離", by_key["vix"]["distance_text"] + by_key["hy_oas"]["distance_text"])
        track = by_key["hy_oas"]["track"]
        self.assertTrue(track["segments"])
        self.assertGreaterEqual(track["marker_pct"], 0)
        self.assertLessEqual(track["marker_pct"], 100)

    def test_track_segments_tile_the_bar_exactly(self):
        """區段要剛好鋪滿 100%，不重疊也不留縫。

        沒寫 min 的閾值帶隱含「前一帶的上界」當下界；若當成從最左邊開始，
        每段都會重疊，寬度加總可以到 230%，畫出來的比例整個是錯的。
        """
        for indicator in self.snapshot["indicators"]:
            track = indicator.get("track")
            if not track:
                continue
            total = sum(s["width_pct"] for s in track["segments"])
            self.assertAlmostEqual(total, 100.0, places=6,
                                   msg="%s 的軌道總寬 %.2f%%" % (indicator["key"], total))
            cursor = 0.0
            for seg in track["segments"]:
                self.assertAlmostEqual(seg["start_pct"], cursor, places=6,
                                       msg="%s 的區段有縫或重疊" % indicator["key"])
                cursor += seg["width_pct"]

    def test_track_band_matches_the_light(self):
        """標記所在的區段，狀態必須跟燈號一致——否則畫面自相矛盾。"""
        for indicator in self.snapshot["indicators"]:
            track = indicator.get("track")
            if not track or indicator["status"] in ("unknown", "info"):
                continue
            at = next((s for s in track["segments"]
                       if s["start_pct"] <= track["marker_pct"] < s["start_pct"] + s["width_pct"]),
                      track["segments"][-1])
            self.assertEqual(at["status"], indicator["status"],
                             "%s 的標記落在 %s 帶，但燈號是 %s"
                             % (indicator["key"], at["status"], indicator["status"]))

    def test_console_css_class_names_are_unique(self):
        """新增樣式不能跟原本的類名撞——`.tb` 原本是頁首標題區塊，
        後來加的同名規則會把 header 的 grid 佈局一起蓋掉，而且不會有任何
        測試變紅，只會版面壞掉。"""
        import re
        path = os.path.join(BASE_DIR, "templates", "console.css")
        with open(path, encoding="utf-8") as handle:
            css = handle.read()
        selectors = re.findall(r"^([.#][\w-]+)\s*\{", css, re.M)
        duplicates = {s for s in selectors if selectors.count(s) > 1}
        self.assertEqual(duplicates, set(), "重複定義的選擇器：%s" % duplicates)

    def test_no_unresolved_placeholders(self):
        self.assertNotIn("__TILE_KEYS__", self.html)

    def test_tiles_and_pressure_rows_expand_into_explanations(self):
        """說明收在 <details> 裡（預設收合），內容從快照的 explain 來，
        不是頁面裡另一份會跟設定檔走鐘的文字。"""
        self.assertIn('<details class="xpl">', self.html)
        self.assertIn('<details class="pex">', self.html)
        self.assertIn("explainList(i)", self.html)
        self.assertNotIn("<details class=\"xpl\" open", self.html)
        # 畫面上的文字是 JS 從內嵌快照組出來的，所以快照裡要有這三段
        by_key = {i["key"]: i for i in self.snapshot["indicators"]}
        from lrconsole.public_page import TILE_KEYS
        for key in TILE_KEYS:
            explain = by_key[key]["explain"]
            self.assertEqual(sorted(explain), ["read", "what", "why"], key)

    def test_refresh_does_not_collapse_open_explanations(self):
        """每 15 分鐘重抓一次；同一次掃描就不重畫，否則讀到一半的說明會被收回去。"""
        self.assertIn("out[0].scan_time !== shown", self.html)

    def test_hero_charts_replace_prose(self):
        """首屏是兩張圖：升級階梯量表 + 壓力分布；文字判讀收進摺疊。"""
        self.assertIn('id="ladder-meter"', self.html)
        self.assertIn('id="pressure-map"', self.html)
        self.assertIn('<details class="prose">', self.html)
        # 壓力分布靠 pct_rank 畫點，指標資料裡必須有這個欄位
        by_key = {i["key"]: i for i in self.snapshot["indicators"]}
        self.assertIsNotNone(by_key["y30"].get("pct_rank"))


class PrecedentTests(unittest.TestCase):
    """傳導鏈的歷史先例——重點是「日圓在第幾幕」要真的被畫出來。"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.code, cls.snapshot, cls.out_dir = run_scan(cls.tmp, CALM)
        cls.chain_b = {c["id"]: c for c in cls.snapshot["chains"]}["B"]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_precedents_reach_the_snapshot(self):
        names = [p["name"] for p in self.chain_b["precedents"]]
        self.assertEqual(len(names), 2)
        self.assertTrue(any("1998" in n for n in names))
        self.assertTrue(any("2024" in n for n in names))

    def test_each_precedent_marks_the_yen_step(self):
        """沒有 kind=yen 的步驟，整段就失去意義——那格才是要對比的東西。"""
        for case in self.chain_b["precedents"]:
            kinds = [s.get("kind") for s in case["steps"]]
            self.assertIn("yen", kinds, "%s 沒有標出日圓那一幕" % case["name"])
            self.assertTrue(case.get("yen_act"), "%s 缺 yen_act" % case["name"])

    def test_the_two_cases_put_the_yen_in_opposite_acts(self):
        by_name = {p["name"]: p for p in self.chain_b["precedents"]}
        late = next(v for k, v in by_name.items() if "1998" in k)
        early = next(v for k, v in by_name.items() if "2024" in k)
        yen_index = lambda c: [s.get("kind") for s in c["steps"]].index("yen")  # noqa: E731
        self.assertGreater(yen_index(late), yen_index(early),
                           "1998 的日圓應該落在比 2024 更後面的位置")
        self.assertIn("最後一幕", late["yen_act"])
        self.assertIn("第一幕", early["yen_act"])

    def test_rendered_in_both_pages(self):
        for name in ("console.html", "index.html"):
            with open(os.path.join(self.out_dir, name), encoding="utf-8") as handle:
                html_text = handle.read()
            self.assertIn("k-yen", html_text, "%s 沒有畫出日圓那一幕" % name)
            self.assertIn("1998", html_text)
            validator = _Validator()
            validator.feed(html_text)
            self.assertEqual(validator.errors, [], "%s 標籤不完整" % name)


class ConsoleDensityTests(unittest.TestCase):
    """說明文字預設收合，但必須還在 DOM 裡——是藏起來，不是刪掉。"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        _, _, cls.out_dir = run_scan(cls.tmp, CALM)
        with open(os.path.join(cls.out_dir, "console.html"), encoding="utf-8") as handle:
            cls.html = handle.read()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_toggle_button_exists(self):
        self.assertIn('id="toggle-notes"', self.html)
        self.assertIn("lrc-show-notes", self.html, "開關狀態要記進 localStorage")

    def test_notes_are_hidden_not_deleted(self):
        self.assertIn('class="note note-only"', self.html)
        # 抽一句具體的註記文字驗證它還在 DOM 裡（現在收在 SRF 的說明列）
        self.assertIn("報稅日", self.html, "註記內容被刪掉了，應該只是收合")
        self.assertIn("note-only{display:none", self.html.replace(" ", ""))

    def test_note_also_available_as_tooltip(self):
        """說明收合時，滑過指標名稱仍要看得到一句話。"""
        self.assertRegex(self.html, r'<td class="k" title="[^"]+">')


class ExplainTests(unittest.TestCase):
    """每個指標都有可收合的白話說明：這是什麼／為什麼要看／怎麼讀。"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        _, cls.snapshot, cls.out_dir = run_scan(cls.tmp, CALM)
        with open(os.path.join(cls.out_dir, "console.html"), encoding="utf-8") as handle:
            cls.html = handle.read()
        with open(os.path.join(BASE_DIR, "config", "indicators.json"), encoding="utf-8") as handle:
            cls.config = json.load(handle)["indicators"]
        cls.visible = [i for i in cls.snapshot["indicators"] if not i["hidden"]]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_every_visible_indicator_has_all_three_parts(self):
        for indicator in self.config:
            if indicator.get("hidden"):
                continue
            explain = indicator.get("explain") or {}
            for part in ("what", "why", "read"):
                self.assertTrue((explain.get(part) or "").strip(),
                                "%s 缺 explain.%s" % (indicator["key"], part))

    def test_explain_reaches_the_snapshot(self):
        for indicator in self.visible:
            self.assertEqual(sorted(indicator["explain"]), ["read", "what", "why"],
                             indicator["key"])

    def test_numbers_in_read_match_the_bands(self):
        """說明裡寫的門檻要跟真正在判燈號的門檻一致。改了 bands 忘了改說明，
        讀者會照著錯的數字判讀——這比沒有說明更糟。"""
        import re

        def numbers(text):
            return {round(float(n.replace(",", "")), 6)
                    for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}

        # 說明用中文的單位寫：$50B 寫成「500 億美元」，230K 寫成「23 萬」
        to_text = {"$B": lambda v: v * 10, "K": lambda v: v / 10}
        for indicator in self.config:
            if indicator.get("hidden") or not indicator.get("bands"):
                continue
            read = indicator["explain"]["read"]
            convert = to_text.get(indicator.get("unit"), lambda v: v)
            edges = {round(convert(b["max"]), 6) for b in indicator["bands"] if "max" in b}
            missing = {e for e in edges if e not in numbers(read)}
            self.assertEqual(missing, set(), "%s 的說明沒有提到門檻 %s：%s"
                             % (indicator["key"], sorted(missing), read))

    def test_console_has_a_toggle_and_a_collapsed_row_per_indicator(self):
        for indicator in self.visible:
            key = indicator["key"]
            self.assertIn('aria-controls="ex-%s"' % key, self.html)
            self.assertIn('<tr class="ex" id="ex-%s">' % key, self.html,
                          "%s 的說明列要預設收合（沒有 open）" % key)
        self.assertEqual(self.html.count('class="exb"'), len(self.visible))
        css = self.html.replace(" ", "")
        self.assertIn("tr.ex{display:none}", css)
        self.assertIn("tr.ex.open{display:table-row}", css)

    def test_console_row_content(self):
        row_start = self.html.index('<tr class="ex" id="ex-hy_oas">')
        row = self.html[row_start:self.html.index("</tr>", row_start)]
        by_key = {i["key"]: i for i in self.visible}
        hy = by_key["hy_oas"]
        for label in ("現在", "這是什麼", "為什麼要看", "怎麼讀", "門檻", "註記"):
            self.assertIn("<dt>%s</dt>" % label, row)
        self.assertIn(hy["display"], row)
        self.assertIn(hy["distance_text"], row)

    def test_explain_rows_span_the_whole_table(self):
        """說明列與層級標題列的 colspan 要等於欄數，少一欄右邊會缺一塊格線。"""
        import re
        head = self.html[self.html.index("<th>指標"):self.html.index("</tr></thead>",
                                                                   self.html.index("<th>指標"))]
        columns = head.count("<th")
        spans = set(re.findall(r'<tr class="(?:ex|tier)"[^>]*><td colspan="(\d+)"', self.html))
        self.assertEqual(spans, {str(columns)})

    def test_global_toggle_also_opens_every_row(self):
        """「顯示說明」要真的把每一列都打開；打開之後仍能一列一列收。"""
        self.assertIn("exbs.forEach(function(b){setRow(b,on);});", self.html)
        self.assertIn("aria-expanded", self.html)

    def test_console_is_well_formed(self):
        validator = _Validator()
        validator.feed(self.html)
        self.assertEqual(validator.errors, [])
        self.assertEqual(validator.stack, [])


class AdSenseTests(unittest.TestCase):
    """廣告是選用的：沒設定就完全不存在，不是用 CSS 藏起來。"""

    def _render(self, site):
        with open(os.path.join(BASE_DIR, "reports", "latest.json"), encoding="utf-8") as handle:
            snapshot = json.load(handle)
        from lrconsole import public_page
        return public_page.render_public_html(snapshot, {}, [], site=site)

    def test_no_third_party_script_when_unconfigured(self):
        """沒填 client 時連 script 標籤都不該產生——訪客不會被第三方追蹤。"""
        for site in (None, {}, {"adsense": {"client": "", "slots": {}}}):
            html_text = self._render(site)
            self.assertNotIn("adsbygoogle", html_text)
            self.assertNotIn("googlesyndication", html_text)

    def test_units_render_only_for_filled_slots(self):
        html_text = self._render({"adsense": {
            "client": "ca-pub-0000000000000000",
            "slots": {"after_hero": "111", "footer": ""},
        }})
        self.assertIn("googlesyndication", html_text)
        self.assertEqual(html_text.count('class="adbox"'), 1,
                         "只有填了 slot 的位置該出現廣告")

    def test_privacy_page_matches_ad_state(self):
        from lrconsole import public_page
        off = public_page.render_privacy_html({})
        self.assertIn("沒有", off)
        self.assertNotIn("AdSense", off)
        on = public_page.render_privacy_html({"adsense": {"client": "ca-pub-1"}})
        self.assertIn("AdSense", on)
        self.assertIn("aboutads.info", on)

    def test_privacy_page_always_written(self):
        tmp = tempfile.mkdtemp()
        try:
            _, _, out_dir = run_scan(tmp, CALM)
            self.assertIn("privacy.html", os.listdir(out_dir))
        finally:
            shutil.rmtree(tmp)


class RebuildTests(unittest.TestCase):
    def test_rebuild_preserves_scan_time_and_changes(self):
        """重畫頁面不是一次新的掃描，時間戳與變更清單都要沿用。"""
        tmp = tempfile.mkdtemp()
        try:
            run_scan(tmp, CALM)
            _, second, out_dir = run_scan(tmp, STRESS)
            self.assertTrue(second["changes"], "第二次掃描應該產生變更清單")

            code = scan.main([
                "--config-dir", os.path.join(BASE_DIR, "config"),
                "--data-dir", os.path.join(tmp, "data"),
                "--out-dir", out_dir,
                "--rebuild", "--notify", "never", "--quiet",
            ])
            self.assertNotEqual(code, scan.EXIT_ERROR)
            with open(os.path.join(out_dir, "latest.json"), encoding="utf-8") as handle:
                rebuilt = json.load(handle)
            self.assertEqual(rebuilt["scan_time"], second["scan_time"])
            self.assertEqual(rebuilt["changes"], second["changes"])
        finally:
            shutil.rmtree(tmp)

    def test_rebuild_keeps_fetch_failures(self):
        """發佈頁面那一步每次都會重畫。重畫沒有抓資料，若把抓取結果重設成
        「成功」，線上的頁面就永遠看不到哪一格抓失敗了。"""
        tmp = tempfile.mkdtemp()
        try:
            _, snap, out_dir = run_scan(tmp, CALM)
            path = os.path.join(out_dir, "latest.json")
            for indicator in snap["indicators"]:
                if indicator["key"] == "move":
                    indicator.update(fetch_ok=False, fetch_detail="HTTP 429",
                                     fetch_provider="yahoo")
                if indicator["key"] == "hy_oas":
                    indicator.update(fetch_ok=True, fetch_detail="1200 點",
                                     fetch_provider="fred")
            snap["data_notes"] = ["MOVE 抓取失敗：HTTP 429"]
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(snap, handle, ensure_ascii=False)

            scan.main([
                "--config-dir", os.path.join(BASE_DIR, "config"),
                "--data-dir", os.path.join(tmp, "data"),
                "--out-dir", out_dir,
                "--rebuild", "--notify", "never", "--quiet",
            ])
            with open(path, encoding="utf-8") as handle:
                rebuilt = json.load(handle)
            by_key = {i["key"]: i for i in rebuilt["indicators"]}
            self.assertFalse(by_key["move"]["fetch_ok"])
            self.assertEqual(by_key["move"]["fetch_detail"], "HTTP 429")
            self.assertEqual(by_key["hy_oas"]["fetch_provider"], "fred")
            self.assertEqual(rebuilt["data_notes"].count("MOVE 抓取失敗：HTTP 429"), 1)
            with open(os.path.join(out_dir, "console.html"), encoding="utf-8") as handle:
                self.assertIn("HTTP 429", handle.read())
        finally:
            shutil.rmtree(tmp)


class SelfTestTests(unittest.TestCase):
    def test_shipped_config_passes(self):
        self.assertEqual(scan.main(["--self-test", "--quiet"]), 0)

    def test_million_denominated_fred_series_are_scaled(self):
        """WTREGEN／WRESBAL／WALCL 在 FRED 的單位是百萬美元。

        漏掉換算不會讓任何測試變紅，只會讓報表出現 $910776B 這種數字，
        還會連累 net_liquidity 與週變動的閾值——所以在這裡釘住。
        """
        with open(os.path.join(BASE_DIR, "config", "indicators.json"), encoding="utf-8") as handle:
            indicators = {i["key"]: i for i in json.load(handle)["indicators"]}
        for key in ("tga", "reserves", "walcl"):
            scale = indicators[key]["sources"][0].get("scale")
            self.assertEqual(scale, 0.001, "%s 少了百萬→十億的換算" % key)
        # RRPONTSYD 本來就是十億，多套一次反而會錯。
        self.assertNotIn("scale", indicators["rrp"]["sources"][0])


class TripwireDeltaTests(unittest.TestCase):
    """「還亮著」不是新聞。改成每天掃之後，一根連續亮著的引信如果每次都
    算觸發，就會每天推播、每天開一張 issue，講的卻是同一件事。"""

    @staticmethod
    def _snap(states):
        return {"tripwires": [{"id": k, "code": k.upper(), "state": v}
                              for k, v in states.items()]}

    def test_no_previous_counts_everything_as_new(self):
        delta = diff_mod.tripwire_delta(self._snap({"a": True, "b": False}), None)
        self.assertEqual(delta["new"], ["A"])
        self.assertEqual(delta["cleared"], [])
        self.assertEqual(delta["ongoing"], [])

    def test_still_lit_is_ongoing_not_new(self):
        before = self._snap({"a": True, "b": False})
        after = self._snap({"a": True, "b": True})
        delta = diff_mod.tripwire_delta(after, before)
        self.assertEqual(delta["new"], ["B"])
        self.assertEqual(delta["ongoing"], ["A"])
        self.assertEqual(delta["cleared"], [])

    def test_cleared_is_reported(self):
        delta = diff_mod.tripwire_delta(self._snap({"a": False}), self._snap({"a": True}))
        self.assertEqual(delta["cleared"], ["A"])
        self.assertEqual(delta["new"], [])

    def test_unknown_state_is_not_a_trigger(self):
        """資料缺時 state 是 None，那是「不知道」，不能當成觸發或解除。"""
        delta = diff_mod.tripwire_delta(self._snap({"a": None}), self._snap({"a": None}))
        self.assertEqual(delta, {"new": [], "cleared": [], "ongoing": []})

    def test_wire_removed_from_config_still_reports_cleared(self):
        delta = diff_mod.tripwire_delta({"tripwires": []}, self._snap({"a": True}))
        self.assertEqual(delta["cleared"], ["A"])

    def test_full_scan_marks_second_identical_scan_as_ongoing(self):
        tmp = tempfile.mkdtemp()
        try:
            _, first, _ = run_scan(tmp, STRESS)
            self.assertTrue(first["tripwire_delta"]["new"], "第一次掃到的引信應算新亮")
            _, second, _ = run_scan(tmp, STRESS)
            self.assertEqual(second["tripwire_delta"]["new"], [])
            self.assertEqual(sorted(second["tripwire_delta"]["ongoing"]),
                             sorted(first["tripwire_delta"]["new"]))
        finally:
            shutil.rmtree(tmp)

    def test_ongoing_only_does_not_notify(self):
        sent = []
        original = scan.notify_mod.send_webhook
        scan.notify_mod.send_webhook = lambda text: (sent.append(text), (True, "stub"))[1]
        tmp = tempfile.mkdtemp()
        try:
            run_scan(tmp, STRESS, extra_args=("--notify", "auto"))
            self.assertEqual(len(sent), 1, "第一次有新引信，應該推播")
            run_scan(tmp, STRESS, extra_args=("--notify", "auto"))
            self.assertEqual(len(sent), 1, "同樣的引信還亮著，不該再推一次")
        finally:
            scan.notify_mod.send_webhook = original
            shutil.rmtree(tmp)

    def test_rebuild_inherits_delta_instead_of_zeroing_it(self):
        """重畫時 previous 就是快照自己，重算必然全空——那會把剛偵測到的
        新引信抹掉，發佈頁面的那一步反而消掉了警報。"""
        tmp = tempfile.mkdtemp()
        try:
            run_scan(tmp, CALM)
            _, scanned, out_dir = run_scan(tmp, STRESS)
            self.assertTrue(scanned["tripwire_delta"]["new"])
            scan.main([
                "--config-dir", os.path.join(BASE_DIR, "config"),
                "--data-dir", os.path.join(tmp, "data"),
                "--out-dir", out_dir,
                "--rebuild", "--notify", "never", "--quiet",
            ])
            with open(os.path.join(out_dir, "latest.json"), encoding="utf-8") as handle:
                rebuilt = json.load(handle)
            self.assertEqual(rebuilt["tripwire_delta"], scanned["tripwire_delta"])
        finally:
            shutil.rmtree(tmp)


class StaleTests(unittest.TestCase):
    """過期門檻要跟著各指標宣告的頻率走。用同一把日頻的尺量所有東西，
    月頻的非農會每天被標成「已 61 天未更新」——天天亮的警告等於沒有警告。"""

    def test_limits_scale_with_frequency(self):
        from lrconsole.evaluate import stale_limit_for
        self.assertEqual(stale_limit_for("每日"), 7)
        self.assertEqual(stale_limit_for("每月"), 75)
        # 「每週三」「每週四」是帶星期的寫法，必須比前綴而不是相等。
        for freq in ("每週", "每週三", "每週四"):
            self.assertEqual(stale_limit_for(freq), 14, freq)

    def test_unknown_or_missing_freq_falls_back(self):
        from lrconsole.evaluate import DEFAULT_STALE_LIMIT_DAYS, stale_limit_for
        for freq in ("", None, "不定期"):
            self.assertEqual(stale_limit_for(freq), DEFAULT_STALE_LIMIT_DAYS)

    def test_monthly_series_two_months_behind_is_not_stale(self):
        """FRED 的月頻標在該月 1 號：6 月的數字要等 7 月初才發、7 月的等 8 月
        初，所以 8/6 當天「6 月」已經 66 天大卻完全正常。"""
        tmp = tempfile.mkdtemp()
        try:
            _, snapshot, _ = run_scan(tmp, CALM)
            payrolls = next(i for i in snapshot["indicators"] if i["key"] == "payrolls")
            self.assertEqual(payrolls["freq"], "每月")
            self.assertFalse(payrolls["stale"],
                             "月頻落後 %s 天不該算過期" % payrolls["stale_days"])
            self.assertGreater(payrolls["stale_limit"], 45)
        finally:
            shutil.rmtree(tmp)

    def test_a_genuinely_frozen_daily_series_is_still_flagged(self):
        """放寬門檻不能連真的壞掉都放過。"""
        tmp = tempfile.mkdtemp()
        try:
            scenario = dict(CALM)
            frozen = (datetime.now(timezone.utc).date() - timedelta(days=40)).isoformat()
            data_dir = os.path.join(tmp, "data")
            write_history(os.path.join(data_dir, "history.csv"), scenario)
            path = os.path.join(data_dir, "history.csv")
            with open(path, encoding="utf-8") as handle:
                rows = handle.read().splitlines()
            kept = [rows[0]] + [r for r in rows[1:] if ",vix," not in r]
            kept.append("%s,vix,15.0" % frozen)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("\n".join(kept) + "\n")

            scan.main([
                "--config-dir", os.path.join(BASE_DIR, "config"),
                "--data-dir", data_dir, "--out-dir", os.path.join(tmp, "reports"),
                "--no-fetch", "--notify", "never", "--quiet",
            ])
            with open(os.path.join(tmp, "reports", "latest.json"), encoding="utf-8") as handle:
                snapshot = json.load(handle)
            vix = next(i for i in snapshot["indicators"] if i["key"] == "vix")
            self.assertTrue(vix["stale"], "日頻停在 40 天前應該要被標出來")
        finally:
            shutil.rmtree(tmp)

    def test_per_indicator_override_wins_over_freq(self):
        """觀測頻率與發佈節奏是兩回事時，寫死門檻，不要為了消警告去改 freq——
        freq 會印在頁面的來源欄給讀者看。"""
        tmp = tempfile.mkdtemp()
        try:
            _, snapshot, _ = run_scan(tmp, CALM)
            tp = next(i for i in snapshot["indicators"] if i["key"] == "term_premium")
            self.assertEqual(tp["freq"], "每日", "序列本身是每日的，不該被改標")
            self.assertEqual(tp["stale_limit"], 40)
        finally:
            shutil.rmtree(tmp)

    def test_bad_override_is_caught_by_self_test(self):
        indicators = [{"key": "x", "label": "X", "sources": [{"provider": "fred", "id": "A"}],
                       "stale_limit_days": 0}]
        problems = scan.self_test(indicators, {"tripwires": [], "ladder": [],
                                               "chains": [], "crowding": []},
                                  lambda *a: None)
        self.assertTrue(any("stale_limit_days" in p for p in problems), problems)

    def test_public_page_reads_the_flag_not_a_hardcoded_number(self):
        """門檻只能有一份。JS 裡再寫一次 7 天，改 Python 那邊就不會生效。"""
        with open(os.path.join(BASE_DIR, "lrconsole", "public_page.py"),
                  encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn("var stale = i.stale", source)
        self.assertNotIn("i.stale_days >", source)


class SourceFallbackTests(unittest.TestCase):
    """備援來源只在「第一個來源失敗」時才用是不夠的。Yahoo 的 ^MOVE 會正常
    回應 200、給滿滿兩年的資料，只是最後一筆停在三週前——那在舊寫法下算
    成功，備援永遠不會被叫到，等於沒加。"""

    class _StubFetcher:
        """依 source["id"] 回傳預先排好的結果，並記錄問了誰。"""

        def __init__(self, plan):
            self.plan = plan
            self.asked = []

        def fetch(self, key, source):
            self.asked.append(source["id"])
            entry = self.plan[source["id"]]
            if entry is None:
                return FetchResult(key, ok=False, provider=source["provider"],
                                   detail="stub 失敗")
            return FetchResult(key, series=Series([(entry, 1.0)]), ok=True,
                               provider=source["provider"])

    @staticmethod
    def _days_ago(days):
        return (datetime.now(timezone.utc).date() - timedelta(days=days)).isoformat()

    def _pick(self, plan, ids):
        indicator = {"key": "x", "freq": "每日",
                     "sources": [{"provider": "p%d" % n, "id": i} for n, i in enumerate(ids)]}
        fetcher = self._StubFetcher(plan)
        chosen, index, failure = scan.pick_source(fetcher, "x", indicator)
        return chosen, index, failure, fetcher.asked

    def test_fresh_primary_short_circuits(self):
        """主來源新鮮就不該再去打備援——省一次網路往返，也避免多餘的失敗訊息。"""
        plan = {"A": self._days_ago(1), "B": self._days_ago(0)}
        chosen, index, _, asked = self._pick(plan, ["A", "B"])
        self.assertEqual(asked, ["A"])
        self.assertEqual(index, 0)
        self.assertEqual(chosen.series.latest_date(), plan["A"])

    def test_stale_but_successful_primary_falls_through_to_backup(self):
        plan = {"A": self._days_ago(21), "B": self._days_ago(1)}
        chosen, index, _, asked = self._pick(plan, ["A", "B"])
        self.assertEqual(asked, ["A", "B"], "主來源過期時必須繼續問備援")
        self.assertEqual(index, 1)
        self.assertEqual(chosen.series.latest_date(), plan["B"])

    def test_all_stale_keeps_the_freshest(self):
        plan = {"A": self._days_ago(30), "B": self._days_ago(12), "C": self._days_ago(40)}
        chosen, index, _, _ = self._pick(plan, ["A", "B", "C"])
        self.assertEqual(index, 1)
        self.assertEqual(chosen.series.latest_date(), plan["B"])

    def test_one_failure_plus_one_success_is_not_a_fetch_failure(self):
        """舊寫法留的是「最後一次嘗試」，主來源成功、備援失敗會被記成抓取失敗，
        整份報表因此掛上假的資料缺口（離開碼 20）。"""
        plan = {"A": self._days_ago(21), "B": None}
        chosen, _, failure, asked = self._pick(plan, ["A", "B"])
        self.assertEqual(asked, ["A", "B"])
        self.assertTrue(chosen.ok, "有一個來源成功就不算抓取失敗")
        self.assertEqual(chosen.series.latest_date(), plan["A"])
        self.assertIsNotNone(failure, "失敗的來源仍要能被記錄下來")

    def test_all_sources_failing_still_reports_failure(self):
        chosen, _, _, _ = self._pick({"A": None, "B": None}, ["A", "B"])
        self.assertFalse(chosen.ok)

    def test_move_has_a_documented_backup_reading(self):
        """MOVE 沒有同尺標的第二來源（FRED 不收這條），備援是另一格指標，
        而且刻意不接進任何規則——尺標不同的替代品去餵為 MOVE 校準的閾值，
        比沒有資料更危險。"""
        with open(os.path.join(BASE_DIR, "config", "indicators.json"),
                  encoding="utf-8") as handle:
            indicators = {i["key"]: i for i in json.load(handle)["indicators"]}
        self.assertIn("vxtlt", indicators)
        self.assertEqual(indicators["vxtlt"]["tier"], indicators["move"]["tier"])
        with open(os.path.join(BASE_DIR, "config", "rules.json"), encoding="utf-8") as handle:
            self.assertNotIn("vxtlt", handle.read())


class PruneTests(unittest.TestCase):
    def test_keeps_newest_n_dates_and_spares_undated_files(self):
        tmp = tempfile.mkdtemp()
        try:
            dates = ["2026-01-%02d" % d for d in range(1, 11)]
            for date in dates:
                for name in ("console-%s.html", "snapshot-%s.json", "summary-%s.md"):
                    open(os.path.join(tmp, name % date), "w").close()
            for name in ("console.html", "index.html", "latest.json", "series.json"):
                open(os.path.join(tmp, name), "w").close()

            scan.prune_dated_reports(tmp, 3, lambda *a: None)
            left = set(os.listdir(tmp))
            for date in dates[-3:]:
                self.assertIn("console-%s.html" % date, left)
            for date in dates[:-3]:
                self.assertNotIn("console-%s.html" % date, left)
                self.assertNotIn("snapshot-%s.json" % date, left)
                self.assertNotIn("summary-%s.md" % date, left)
            # 沒有日期的那幾個是每次掃描都要覆寫的正本，絕對不能被掃到。
            for name in ("console.html", "index.html", "latest.json", "series.json"):
                self.assertIn(name, left)
        finally:
            shutil.rmtree(tmp)

    def test_zero_means_no_pruning(self):
        tmp = tempfile.mkdtemp()
        try:
            open(os.path.join(tmp, "summary-2020-01-01.md"), "w").close()
            scan.prune_dated_reports(tmp, 0, lambda *a: None)
            self.assertIn("summary-2020-01-01.md", os.listdir(tmp))
        finally:
            shutil.rmtree(tmp)


class ScheduleTests(unittest.TestCase):
    """排程的間隔判定。這一類錯誤不會讓任何東西變紅，只會讓掃描默默不跑。"""

    def _run_wrapper(self, stamp_epoch):
        import subprocess
        tmp = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(tmp, "scripts"))
            os.makedirs(os.path.join(tmp, "data"))
            shutil.copy(os.path.join(BASE_DIR, "scripts", "run_scan.sh"),
                        os.path.join(tmp, "scripts", "run_scan.sh"))
            with open(os.path.join(tmp, "data", ".last_scan"), "w") as handle:
                handle.write("%d\n" % stamp_epoch)
            # LRC_PYTHON=true 讓包裝腳本走完流程但不真的跑掃描。
            proc = subprocess.run(
                ["bash", os.path.join(tmp, "scripts", "run_scan.sh")],
                env={**os.environ, "LRC_PYTHON": "true"},
                capture_output=True, text=True, timeout=60)
            return proc.returncode, proc.stdout + proc.stderr
        finally:
            shutil.rmtree(tmp)

    def test_default_interval_is_daily(self):
        with open(os.path.join(BASE_DIR, "scripts", "run_scan.sh"), encoding="utf-8") as handle:
            self.assertIn("${LRC_INTERVAL_DAYS:-1}", handle.read())

    def test_same_day_is_skipped_with_its_own_exit_code(self):
        """跳過必須跟「跑完了」分得開：跳過時 reports/ 是上一次的內容，
        呼叫端若當成本次結果，昨天的引信會被重新當成新的。"""
        import time
        code, output = self._run_wrapper(int(time.time()))
        self.assertEqual(code, 5)
        self.assertIn("本次跳過", output)

    def test_schedule_jitter_does_not_lose_a_day(self):
        """GitHub 的排程實測延遲 1:26～2:45（跨度 1 小時 18 分），兩次實際執行
        會相隔 22～26 小時。門檻若是整整 24 小時，只要前一次晚、這一次早就會
        整天不掃——而且不會有任何東西變紅，只是默默沒資料。"""
        import time
        now = int(time.time())
        for hours in (23, 22, 19):
            code, output = self._run_wrapper(now - hours * 3600)
            self.assertNotEqual(code, 5, "距上次 %d 小時不該被跳過" % hours)
            self.assertIn("開始掃描", output)

    def test_far_too_soon_is_still_skipped(self):
        """容許提前 6 小時，不是不管間隔。"""
        import time
        code, _ = self._run_wrapper(int(time.time()) - 10 * 3600)
        self.assertEqual(code, 5)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        path = os.path.join(BASE_DIR, ".github", "workflows", "scan.yml")
        with open(path, encoding="utf-8") as handle:
            self.text = handle.read()

    def test_scheduled_after_us_close(self):
        """22:00 UTC ＝ 美東 17:00／18:00，夏令冬令都在收盤與 H.15 發佈之後。
        12:00 UTC 是開盤前，抓到的永遠是前一個交易日。"""
        self.assertIn('cron: "0 22 * * *"', self.text)

    def test_issue_is_gated_on_new_wires_not_on_exit_code(self):
        self.assertIn("steps.delta.outputs.new_count", self.text)
        self.assertNotIn("steps.scan.outputs.status == '10'", self.text)

    def test_delta_step_is_skipped_when_the_scan_did_not_run(self):
        """間隔沒到時 reports/latest.json 是上一次的，不能拿來判斷「新引信」。"""
        self.assertIn("steps.scan.outputs.ran == '1'", self.text)


class ComparisonTermsTests(unittest.TestCase):
    """刻度的門檻直接從規則拆出來，不另外存一份。拆不動就說拆不動，不猜。"""

    def test_single_comparison(self):
        self.assertEqual(comparison_terms("hy_oas > 450"), ("any", [("hy_oas", ">", 450.0)]))

    def test_or_and_negative_constants(self):
        self.assertEqual(comparison_terms("vix > 30 or usdjpy_pct1 <= -2"),
                         ("any", [("vix", ">", 30.0), ("usdjpy_pct1", "<=", -2.0)]))

    def test_and(self):
        mode, terms = comparison_terms("y30_d5 >= 0.15 and dxy_pct5 <= -1.0")
        self.assertEqual(mode, "all")
        self.assertEqual(terms, [("y30_d5", ">=", 0.15), ("dxy_pct5", "<=", -1.0)])

    def test_constant_on_the_left_is_normalised(self):
        self.assertEqual(comparison_terms("450 < hy_oas"), ("any", [("hy_oas", ">", 450.0)]))

    def test_shapes_it_cannot_read_return_none(self):
        for expr in ("true", "abs(x) > 3", "x + y > 3", "a == 1", "1 < a < 3",
                     "(a > 1 and b > 2) or c > 3", "a > b", "", None):
            self.assertIsNone(comparison_terms(expr), expr)


class ProximityTests(unittest.TestCase):
    """距下一階：0＝平常、1＝觸發，而且只有規則真的成立時才會是 1。"""

    CFG = {
        "hy_oas": {"key": "hy_oas", "label": "HY OAS", "unit": "bps", "decimals": 0, "freq": "每日"},
        "usdjpy": {"key": "usdjpy", "label": "USD/JPY", "unit": "", "decimals": 2, "freq": "每日"},
        "y30": {"key": "y30", "label": "30Y", "unit": "%", "decimals": 3, "freq": "每日"},
        "sofr_iorb": {"key": "sofr_iorb", "label": "SOFR − IORB", "unit": "bps",
                      "decimals": 0, "freq": "每日"},
    }

    @staticmethod
    def _dated(values):
        start = datetime(2024, 1, 1)
        return Series([((start + timedelta(days=i)).strftime("%Y-%m-%d"), float(v))
                       for i, v in enumerate(values)])

    def setUp(self):
        self.series = {
            "hy_oas": self._dated([300.0] * 200),          # 平常＝300
            "usdjpy": self._dated([100.0, 100.5] * 100),   # 典型單日 ±0.5%
            "y30": self._dated([5.0 + 0.01 * (i % 2) for i in range(200)]),
            "sofr_iorb": self._dated([-3.0] * 200),
        }

    def _prox(self, expr, metrics):
        return evaluate_mod._rung_proximity(expr, metrics, self.series, self.CFG)

    def test_level_runs_from_median_to_trigger(self):
        prox = self._prox("hy_oas > 450", {"hy_oas": 375.0})
        self.assertAlmostEqual(prox["position"], 0.5)
        gauge = prox["gauges"][0]
        self.assertEqual((gauge["current_text"], gauge["trigger_text"]), ("375 bps", "450 bps"))

    def test_one_exactly_when_the_rule_fires(self):
        for value, fires in ((451.0, True), (450.0, False), (449.9, False)):
            prox = self._prox("hy_oas > 450", {"hy_oas": value})
            self.assertEqual(evaluate("hy_oas > 450", {"hy_oas": value}), fires)
            if fires:
                self.assertEqual(prox["position"], 1.0)
            else:
                self.assertLess(prox["position"], 1.0, "沒觸發就不能畫到紅線上")

    def test_calmer_than_usual_sits_at_zero(self):
        self.assertEqual(self._prox("hy_oas > 450", {"hy_oas": 250.0})["position"], 0.0)

    def test_change_gauge_starts_at_a_typical_move_not_zero(self):
        """用 0 當錨點，USD/JPY 隨便一天 −0.4% 就會被畫成往去槓桿走了兩成。"""
        ordinary = self._prox("usdjpy_pct1 <= -2", {"usdjpy_pct1": -0.4})
        self.assertEqual(ordinary["position"], 0.0)
        big = self._prox("usdjpy_pct1 <= -2", {"usdjpy_pct1": -1.25})
        self.assertAlmostEqual(big["position"], 0.5, places=2)
        self.assertEqual(big["gauges"][0]["current_text"], "-1.2%")

    def test_percentage_point_changes_are_shown_in_bps(self):
        gauge = self._prox("y30_d5 >= 0.15", {"y30_d5": 0.02})["gauges"][0]
        self.assertEqual((gauge["current_text"], gauge["trigger_text"]), ("+2 bps", "+15 bps"))

    def test_streak_counts_from_zero(self):
        prox = self._prox("sofr_iorb_pos_streak >= 3", {"sofr_iorb_pos_streak": 1})
        self.assertAlmostEqual(prox["position"], 0.333)
        self.assertEqual(prox["gauges"][0]["current_text"], "1 天")

    def test_or_takes_the_closest_leg_and_and_takes_the_weakest(self):
        metrics = {"hy_oas": 375.0, "usdjpy_pct1": 0.3}
        either = self._prox("usdjpy_pct1 <= -2 or hy_oas > 450", metrics)
        self.assertAlmostEqual(either["position"], 0.5)
        self.assertEqual(either["gauges"][0]["var"], "hy_oas", "最接近觸發的那條排第一")
        both = self._prox("usdjpy_pct1 <= -2 and hy_oas > 450", metrics)
        self.assertEqual(both["position"], 0.0)

    def test_missing_half_makes_the_whole_rung_unknown(self):
        """跟 evaluate() 同一個原則：拿剩下那半畫出「離觸發很遠」＝把抓不到當成沒問題。"""
        prox = self._prox("usdjpy_pct1 <= -2 or hy_oas > 450", {"hy_oas": 375.0})
        self.assertIsNone(prox["position"])

    def test_floor_rung_has_no_scale(self):
        self.assertIsNone(self._prox("true", {}))

    def test_every_shipped_rung_above_the_floor_gets_a_scale(self):
        """有人把某階改成解析器拆不動的寫法時，畫面會默默少一條刻度——在這裡擋。"""
        tmp = tempfile.mkdtemp()
        try:
            _, snapshot, _ = run_scan(tmp, CALM)
            for rung in snapshot["ladder"]:
                if rung["level"] == 1:
                    self.assertIsNone(rung["proximity"])
                    continue
                self.assertIsNotNone(rung["proximity"], "第 %d 階拆不出刻度" % rung["level"])
                self.assertIsNotNone(rung["proximity"]["position"], "第 %d 階" % rung["level"])
        finally:
            shutil.rmtree(tmp)


class BreadthTests(unittest.TestCase):
    """同一個階也有輕重：8 月初和 10 月都是第 1 階，亮燈數卻差很多。"""

    def test_counts_skip_hidden_and_unrated(self):
        snap = {"indicators": [
            {"status": "alarm", "hidden": False}, {"status": "watch", "hidden": False},
            {"status": "ok", "hidden": False}, {"status": "unknown", "hidden": False},
            {"status": "info", "hidden": False}, {"status": "alarm", "hidden": True}]}
        counts = evaluate_mod.status_breadth(snap)
        self.assertEqual((counts["lit"], counts["rated"]), (2, 3),
                         "沒燈號（無資料／僅記錄）不能算成正常，隱藏的也不算")

    def test_lookback_uses_the_same_ruler_on_older_data(self):
        """只動最近 10 個交易日的 HY：今天多一盞，30 天前那排完全不變。"""
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "history.csv")
            write_history(path, CALM)
            ind, rules, _ = scan.load_configs(os.path.join(BASE_DIR, "config"))
            series_map, notes = evaluate_mod.resolve_series(ind, {}, load_history(path),
                                                            record_failures=False)
            scan_time = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")

            def lookback(series):
                snap = evaluate_mod.build_snapshot(ind, rules, series, notes, scan_time)
                return evaluate_mod.breadth_lookback(ind, rules, series, snap)

            base = lookback(series_map)
            hy = series_map["hy_oas"].points
            bumped = dict(series_map)
            bumped["hy_oas"] = Series([(d, 400.0 if i >= len(hy) - 10 else v)
                                       for i, (d, v) in enumerate(hy)])
            after = lookback(bumped)

            self.assertEqual(after["now"]["lit"], base["now"]["lit"] + 1)
            self.assertEqual(after["then"], base["then"])
            expected = (datetime.now(timezone.utc).date() - timedelta(days=30)).isoformat()
            self.assertEqual(base["then_date"], expected)
        finally:
            shutil.rmtree(tmp)


class LadderDisplayTests(unittest.TestCase):
    """首屏不能只寫「第 1 階」：要看得出離下一階多遠、整盤比 30 天前亮了幾盞。"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        _, cls.snapshot, cls.out_dir = run_scan(cls.tmp, CALM)

        def read(name):
            with open(os.path.join(cls.out_dir, name), encoding="utf-8") as handle:
                return handle.read()
        cls.index = read("index.html")
        cls.console = read("console.html")
        cls.summary = read("summary-%s.md" % cls.snapshot["scan_time"][:10])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_snapshot_carries_both(self):
        self.assertEqual(self.snapshot["level"], 1)
        breadth = self.snapshot["breadth"]
        self.assertEqual(set(breadth), {"days", "then_date", "now", "then"})
        self.assertEqual(breadth["days"], 30)

    def test_public_page_draws_both(self):
        for marker in ('id="next-rungs"', 'id="breadth"', "renderNextRungs(snap)",
                       "renderBreadth(snap)"):
            self.assertIn(marker, self.index)
        validator = _Validator()
        validator.feed(self.index)
        self.assertEqual(validator.errors, [])

    def test_full_console_entry_sits_in_the_header(self):
        """入口要在頁首：手機上首屏有 1200px 高，放在首屏底部就看不到了。"""
        header = self.index[self.index.index("<header>"):self.index.index("</header>")]
        self.assertIn('class="tofull" href="console.html"', header)
        gauges = sum(1 for i in self.snapshot["indicators"] if not i["hidden"])
        self.assertIn("全部 %d 格指標" % gauges, header, "格數要數出來，不能寫死")

    def test_console_links_back_to_the_overview_from_its_header(self):
        header = self.console[self.console.index("<header>"):self.console.index("</header>")]
        self.assertIn('class="toback" href="index.html"', header,
                      "用 index.html 不用 ./——用 file:// 開時 ./ 是資料夾列表")

    def test_console_has_one_bar_per_rung_above_the_current_one(self):
        self.assertEqual(self.console.count('<span class="nbar'), 4)
        self.assertIn('class="breadth-line"', self.console)

    def test_summary_mentions_both(self):
        self.assertIn("整盤亮燈", self.summary)
        self.assertIn("距下一階", self.summary)


class EarlyWarningTests(unittest.TestCase):
    """預警層：速度與背離。最重要的一條是「回測說的話＝這台控制盤當天會說的話」。"""

    @staticmethod
    def _dated(values, start="2025-01-06"):
        base = datetime.strptime(start, "%Y-%m-%d")
        return Series([((base + timedelta(days=i)).strftime("%Y-%m-%d"), float(v))
                       for i, v in enumerate(values)])

    def test_history_matches_live_metrics_on_every_date(self):
        """回測若用了不同的公式，它驗證的就不是這台控制盤。逐日、逐個變數比對：
        把序列截到那一天，用即時的 build_metrics 算一次，兩者必須一樣。"""
        from lrconsole.early_warning import metric_history
        import math
        values = [5 + 3 * math.sin(i / 4.0) + (0 if i % 17 else -9) for i in range(80)]
        values[30] = 0.0  # pct 遇到 0 要回 None
        for unit in ("%", ""):
            series = self._dated(values)
            names = [n for n in build_metrics({"x": series}, {"x": unit})]
            for name in names:
                hist = metric_history(name, series, unit, key="x")
                for i in range(len(values)):
                    live = build_metrics({"x": Series(series.points[:i + 1])}, {"x": unit}).get(name)
                    if live is None:
                        self.assertIsNone(hist[i], "%s @%d（unit=%r）" % (name, i, unit))
                    else:
                        self.assertAlmostEqual(hist[i], live, places=9,
                                               msg="%s @%d（unit=%r）" % (name, i, unit))

    def test_names_the_live_engine_lacks_stay_unknown(self):
        from lrconsole.early_warning import metric_history
        series = self._dated(range(1, 90))
        for name in ("x_d10", "x_dd30", "x_pct5_bps", "x_foo"):
            self.assertTrue(all(v is None for v in metric_history(name, series, "%", key="x")),
                            "%s 即時判讀是未知，回測不能算出數字" % name)

    def test_episodes_merge_short_gaps_only(self):
        from lrconsole.early_warning import find_episodes
        lit = [0, 2, 2, 0, 0, 0, 0, 0, 2, None, 0, 0, 0, 0, 0, 0, 0, 3]
        # 第 2 到第 8 天之間斷了 5 天，算同一波；之後斷 8 天，算新的一波
        self.assertEqual(find_episodes(lit, 2, 5), [(1, 8), (17, 17)])

    def test_classification(self):
        from lrconsole.early_warning import _classify
        axis = ["d%02d" % i for i in range(40)]
        calm, quiet = [True] * 40, [False] * 40
        self.assertEqual(_classify(0, axis, [False] * 40, quiet, 30)["result"], "concurrent",
                         "亮起時股市已經在跌，只能算確認")
        hit = list(quiet)
        hit[12] = True
        self.assertEqual(_classify(0, axis, calm, hit, 30), {"result": "hit", "lead": 12,
                                                             "hit_date": "d12"})
        self.assertEqual(_classify(0, axis, calm, quiet, 30)["result"], "miss")
        self.assertEqual(_classify(25, axis, calm, quiet, 30)["result"], "pending",
                         "窗口還沒走完不能算誤報")

    def test_weekends_are_not_evaluation_days(self):
        """FRED 的 ICE 利差在月底會標週末日期；把週六當判讀日，就會出現「起點是週六」的一波。"""
        from lrconsole.early_warning import _replay
        series = self._dated(range(1, 30), start="2026-02-23")  # 含 2/28（週六）、3/1（週日）
        axis, _, _ = _replay(["x_d1 > 0"], {"x": series}, {"x": ""})
        self.assertNotIn("2026-02-28", axis)
        self.assertNotIn("2026-03-01", axis)

    def test_missing_series_means_unknown_not_quiet(self):
        """抓不到 MOVE 時，「5 條只亮 2 條」是假的——今天的數字必須是未知。"""
        from lrconsole import early_warning
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "history.csv")
            write_history(path, STRESS)
            ind, rules, _ = scan.load_configs(os.path.join(BASE_DIR, "config"))
            series_map, _ = evaluate_mod.resolve_series(ind, {}, load_history(path),
                                                        record_failures=False)
            series_map.pop("move")
            ew = early_warning.build(rules, ind, series_map)
            self.assertIsNone(ew["count"])
            self.assertFalse(ew["active"])
        finally:
            shutil.rmtree(tmp)

    def test_stress_lights_it_and_onset_fires_once(self):
        tmp = tempfile.mkdtemp()
        try:
            _, first, out_dir = run_scan(tmp, STRESS)
            ew = first["early_warning"]
            self.assertTrue(ew["active"])
            self.assertGreaterEqual(ew["count"], 2)
            self.assertTrue(ew["new_onset"], "第一次看到這一波：要通知")
            self.assertTrue(first["verdict"]["paragraphs"][0].startswith("預警 "),
                            "判讀第一段要先講方向")

            _, second, _ = run_scan(tmp, STRESS)
            self.assertFalse(second["early_warning"]["new_onset"], "同一波不重複通知")

            scan.main(["--config-dir", os.path.join(BASE_DIR, "config"),
                       "--data-dir", os.path.join(tmp, "data"), "--out-dir", out_dir,
                       "--rebuild", "--notify", "never", "--quiet"])
            with open(os.path.join(out_dir, "latest.json"), encoding="utf-8") as handle:
                rebuilt = json.load(handle)
            self.assertFalse(rebuilt["early_warning"]["new_onset"],
                             "重畫沿用上一份，不能憑空宣稱有新的一波")
        finally:
            shutil.rmtree(tmp)

    def test_todays_state_matches_live_evaluation(self):
        """首屏的「今天亮幾條」必須跟直接拿即時變數判讀的結果一樣。"""
        from lrconsole import early_warning
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "history.csv")
            write_history(path, STRESS)
            ind, rules, _ = scan.load_configs(os.path.join(BASE_DIR, "config"))
            series_map, _ = evaluate_mod.resolve_series(ind, {}, load_history(path),
                                                        record_failures=False)
            metrics = build_metrics(series_map, {i["key"]: i.get("unit", "") for i in ind})
            ew = early_warning.build(rules, ind, series_map)
            for signal in ew["signals"]:
                self.assertEqual(signal["state"], evaluate(signal["expr"], metrics), signal["id"])
        finally:
            shutil.rmtree(tmp)

    def test_calm_scenario_stays_quiet(self):
        tmp = tempfile.mkdtemp()
        try:
            _, snapshot, _ = run_scan(tmp, CALM)
            self.assertFalse(snapshot["early_warning"]["active"])
            self.assertFalse(snapshot["early_warning"]["new_onset"])
        finally:
            shutil.rmtree(tmp)

    def test_change_list_reports_onset_growth_and_clear(self):
        def ew(active, count, since, lit):
            return {"active": active, "count": count, "total": 5, "since": since,
                    "signals": [{"code": c, "state": True} for c in lit]}
        onset = diff_mod._early_warning_changes(ew(True, 2, "2026-09-23", ["A", "B"]), None)
        self.assertEqual(onset[0][0], "alert")
        self.assertIn("自 2026-09-23 起", onset[0][1])
        grew = diff_mod._early_warning_changes(ew(True, 3, "2026-09-23", ["A", "B", "C"]),
                                               ew(True, 2, "2026-09-23", ["A", "B"]))
        self.assertEqual(grew[0][0], "warn")
        self.assertIn("新亮：C", grew[0][1])
        cleared = diff_mod._early_warning_changes(ew(False, 1, None, ["A"]),
                                                  ew(True, 2, "2026-09-23", ["A", "B"]))
        self.assertEqual(cleared[0][0], "info")
        self.assertEqual(diff_mod._early_warning_changes(ew(True, 2, "2026-09-23", ["A", "B"]),
                                                         ew(True, 2, "2026-09-23", ["A", "B"])), [])

    def test_a_dip_inside_an_episode_is_not_a_new_episode(self):
        """2026/10/28–11/2 只剩 1 條亮、11/3 回到 2 條：merge_gap 內，回測與畫面都算
        同一波（起點 9/23），通知卻開了一張「自 9/23 起」的新 issue，晚了六週。"""
        from lrconsole.early_warning import is_new_episode
        now = {"active": True, "count": 2, "total": 5, "since": "2026-09-23",
               "signals": [{"code": "A", "state": True}, {"code": "B", "state": True}]}
        dipped = {"active": False, "count": 1, "total": 5, "since": None,
                  "signals": [{"code": "A", "state": True}],
                  "record": {"episodes": [{"start": "2026-09-23", "end": "2026-10-27"}]}}
        self.assertFalse(is_new_episode(now, dipped))
        changes = diff_mod._early_warning_changes(now, dipped)
        self.assertEqual(changes[0][0], "warn")
        self.assertIn("同一波", changes[0][1])
        self.assertFalse(scan.early_warning_onset(now, {"early_warning": dipped}))

        finished = dict(dipped, record={"episodes": [{"start": "2026-07-31", "end": "2026-07-31"}]})
        self.assertTrue(is_new_episode(now, finished), "上一波早就結束了，這是新的一波")
        self.assertTrue(is_new_episode(now, None), "沒有上一份紀錄：亮著的算新的")

    def test_pages_summary_and_workflow_carry_it(self):
        tmp = tempfile.mkdtemp()
        try:
            _, snapshot, out_dir = run_scan(tmp, STRESS)

            def read(name):
                with open(os.path.join(out_dir, name), encoding="utf-8") as handle:
                    return handle.read()
            index, console = read("index.html"), read("console.html")
            summary = read("summary-%s.md" % snapshot["scan_time"][:10])
            self.assertIn('id="early-warning"', index)
            self.assertIn("renderEarlyWarning(snap)", index)
            self.assertIn("SECTION W", console)
            self.assertIn("回測紀錄", console)
            self.assertIn("**預警**", summary)
        finally:
            shutil.rmtree(tmp)
        with open(os.path.join(BASE_DIR, ".github", "workflows", "scan.yml"),
                  encoding="utf-8") as handle:
            workflow = handle.read()
        self.assertIn("steps.delta.outputs.ew_new == '1'", workflow,
                      "issue 只在新一波的起點開，不是每天亮著就開")

    def test_self_test_checks_early_warning_rules(self):
        rules = {"tripwires": [], "ladder": [], "chains": [], "crowding": [],
                 "early_warning": {"signals": [{"id": "bad", "expr": "nope_d20 > 1"}],
                                   "record": {"outcome_expr": "also_nope < 0"}}}
        indicators = [{"key": "x", "label": "X", "sources": [{"provider": "fred", "id": "X"}]}]
        problems = scan.self_test(indicators, rules, lambda *a: None)
        self.assertTrue(any("預警 bad" in p for p in problems), problems)
        self.assertTrue(any("outcome_expr" in p for p in problems), problems)


class DarkThemeTests(unittest.TestCase):
    """深色主題：顏色全部集中在 :root，兩份樣式表數值一致，字色都讀得到。"""

    import re as _re
    COLOR = _re.compile(r"#[0-9A-Fa-f]{3,6}\b|rgba?\([^)]*\)")

    @classmethod
    def setUpClass(cls):
        from lrconsole import public_page
        with open(os.path.join(BASE_DIR, "templates", "console.css"), encoding="utf-8") as handle:
            cls.sheets = {"console.css": handle.read(), "public _CSS": public_page._CSS}

    @staticmethod
    def _root(css):
        start = css.index(":root{")
        return css[start:css.index("}", start)]

    def _tokens(self, css):
        import re
        return dict(re.findall(r"--([\w-]+):\s*(#[0-9A-Fa-f]{6})", self._root(css)))

    def test_no_colors_outside_root(self):
        """寫死在規則裡的顏色是換主題時一定會漏掉的那個——淺色時代的
        rgba(255,255,255,.85) 在深色底上就是一塊刺眼的白。"""
        for name, css in self.sheets.items():
            rest = css[css.index("}", css.index(":root{")):]
            self.assertEqual(self.COLOR.findall(rest), [], name)

    def test_both_sheets_share_the_same_palette(self):
        public, console = (self._tokens(self.sheets[n]) for n in ("public _CSS", "console.css"))
        for key in ("paper", "ink", "ink-soft", "ink-faint", "rule", "ok", "watch", "press", "alarm",
                    "dead"):
            self.assertEqual(public[key].upper(), console[key].upper(), "--%s 兩邊不一致" % key)

    def test_every_text_color_is_readable_on_the_background(self):
        def lum(hexcolor):
            h = hexcolor.lstrip("#")
            c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
            c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
            return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

        tokens = self._tokens(self.sheets["public _CSS"])
        paper = lum(tokens["paper"])
        self.assertLess(paper, 0.01, "背景要是黑的")
        for key in ("ink", "ink-soft", "ink-faint", "dead", "ok", "watch", "press", "alarm"):
            ratio = (lum(tokens[key]) + 0.05) / (paper + 0.05)
            self.assertGreaterEqual(ratio, 4.5, "--%s 對底色只有 %.2f:1" % (key, ratio))


if __name__ == "__main__":
    unittest.main(verbosity=2)
