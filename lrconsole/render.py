"""把 snapshot 畫回原本那張製圖風格的控制盤。

版面與 CSS 沿用手工版（templates/console.css），差別只在所有數字、燈號、
節點狀態都由 snapshot 決定，並多了一段「與上次掃描的差異」。
"""

import html
import os

__all__ = ["render_html"]

_TEMPLATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "templates")

_STATUS_CLASS = {"ok": "ok", "watch": "watch", "press": "press",
                 "alarm": "alarm", "unknown": "unknown", "info": "info"}


def _esc(text):
    return html.escape(str(text if text is not None else ""), quote=True)


def _mark(status):
    cls = _STATUS_CLASS.get(status, "unknown")
    return '<span class="m m-%s"></span>' % cls


def _tcls(status):
    return "t-%s" % _STATUS_CLASS.get(status, "unknown")


def _read_css():
    path = os.path.join(_TEMPLATE_DIR, "console.css")
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def _header(snapshot):
    strip = []
    for tier in sorted(snapshot["tiers"]):
        info = snapshot["tiers"][tier]
        strip.append(
            '<div>\n'
            '  <div class="anno">TIER %d &nbsp;%s</div>\n'
            '  <b class="%s">%s%s</b>\n'
            '  <div class="rd">%s</div>\n'
            '</div>' % (tier, _esc(info["short"]), _tcls(info["status"]),
                        _mark(info["status"]), _esc(info["label"]), _esc(info["readout"])))

    return (
        '<header>\n'
        '  <div class="tb">\n'
        '    <div>\n'
        # 用 index.html 而不是 ./：存成單檔或用 file:// 開的時候，./ 會變成資料夾
        # 列表而不是總覽頁。帶日期的存檔（console-日期.html）也在同一層，一樣適用。
        '      <a class="toback" href="index.html">← 回到總覽</a>\n'
        '      <div class="anno">系統壓力盤 / SYSTEMIC PRESSURE CONSOLE</div>\n'
        '      <h1>流動性與尾部風險監測 <span>AUTO</span></h1>\n'
        '    </div>\n'
        '    <div class="tb-meta anno">\n'
        '      <div>資料截至 &nbsp;%s</div>\n'
        '      <div>掃描時間 &nbsp;%s</div>\n'
        '      <div>層級 &nbsp;TIER 1–5 ＋ 擁擠層</div>\n'
        '      <div>判定 &nbsp;<span class="%s">第 %d 階</span></div>\n'
        '      <div><button id="toggle-notes" class="nbtn" type="button">顯示說明</button></div>\n'
        '    </div>\n'
        '  </div>\n'
        '  <div class="strip">\n%s\n  </div>\n'
        '</header>' % (
            _esc(snapshot.get("data_as_of") or "—"),
            _esc(snapshot["scan_time"][:16].replace("T", " ")),
            _tcls(snapshot["overall_status"]), snapshot["level"],
            "\n".join(strip)))


def _verdict(snapshot):
    verdict = snapshot["verdict"]
    paragraphs = "\n".join("    <p>%s</p>" % _esc(p) for p in verdict["paragraphs"])
    fired = [w for w in snapshot["tripwires"] if w["state"] is True]
    unknown = [w for w in snapshot["tripwires"] if w["state"] is None]

    side = [
        '    <div class="anno">本次掃描</div>',
        '    <dl>',
        '      <dt>觸發中的引信</dt><dd>%s</dd>' % (
            "、".join(_esc(w["code"]) for w in fired) if fired else "無"),
        '      <dt>無法判定</dt><dd>%s</dd>' % (
            "、".join(_esc(w["code"]) for w in unknown) if unknown else "無"),
        '      <dt class="note-only">判讀原則</dt><dd class="note-only">資金流動性 ≠ 市場流動性。Tier 1 是水管、慢變數；Tier 3／4 可在數小時內蒸發。水管型指標是落後指標。</dd>',
        '      <dt class="note-only">看速度，不看水位</dt><dd class="note-only">USD/JPY 的水位不是警報，單日反轉 −2% 才是。30Y 同理：關鍵是單日 +10bps 與黏著度。</dd>',
        '    </dl>',
    ]

    return (
        '<div class="verdict">\n'
        '  <div>\n'
        '    <span class="tag %s">第 %d 階 · %s</span>\n'
        '    <h2>%s</h2>\n%s\n'
        '  </div>\n'
        '  <div class="side">\n%s\n  </div>\n'
        '</div>' % (
            _tcls(snapshot["overall_status"]), snapshot["level"],
            _esc(next((r["title"] for r in snapshot["ladder"] if r["here"]), "")),
            _esc(verdict["headline"]), paragraphs, "\n".join(side)))


def _changes(snapshot, changes):
    rows = []
    for severity, text in changes:
        rows.append(
            '    <div class="chg-row"><span class="sev sev-%s">%s</span><span>%s</span></div>'
            % (severity, {"alert": "觸發", "warn": "留意", "info": "記錄"}.get(severity, "記錄"),
               _esc(text)))
    return (
        '<section>\n'
        '  <div class="shead"><h3>本次變化</h3>'
        '<span class="anno">DELTA · 與上次掃描相比</span>'
        '<span class="anno">SECTION 0</span></div>\n'
        '  <p class="lede note-only">自動掃描的重點不在重印水位，而在標出<strong>移動</strong>：'
        '階梯升降、引信開關、傳導鏈節點推進，以及超過門檻的數值變動。</p>\n'
        '  <div class="changes">\n%s\n  </div>\n'
        '</section>' % "\n".join(rows))


def _crowding(snapshot):
    cards = []
    for card in snapshot["crowding"]:
        readout = ('        <div class="rdout">%s</div>' % _esc(card["readout"])) if card["readout"] else ""
        cards.append(
            '    <div class="cw">\n'
            '      <div class="lv %s">%s%s</div>\n'
            '      <h4>%s</h4>\n'
            '      <dl class="note-only">\n'
            '        <dt>擁擠度</dt><dd>%s</dd>\n'
            '        <dt>觸發器</dt><dd>%s</dd>\n'
            '      </dl>\n%s\n'
            '    </div>' % (
                _tcls(card["level"]), _mark(card["level"]), _esc(card["state_text"]),
                _esc(card["title"]), _esc(card["density"]), _esc(card["trigger"]), readout))

    return (
        '<section>\n'
        '  <div class="shead"><h3>擁擠層</h3>'
        '<span class="anno">CROWDING · 槓桿堆在哪裡</span>'
        '<span class="anno">SECTION A</span></div>\n'
        '  <p class="lede note-only">尾部風險無法預測觸發點，但可以監控「槓桿堆在哪裡」。'
        '這一層不產生燈號，它決定<strong>一旦有事，瀑布會從哪裡開始</strong>。'
        '引信長度＝部位擁擠度；觸發器＝會點燃它的具體事件。</p>\n'
        '  <div class="crowd">\n%s\n  </div>\n'
        '</section>' % "\n".join(cards))


def _sparkline(values, status, width=104, height=22):
    """伺服器端產生的火花線。

    刻意不用 JS：這張表是密度優先的工程視圖，關掉 JS 或存成單一檔案時
    走勢也該還在。近 20 個觀測用狀態色，其餘弱化——整條線都在喊等於沒喊。
    """
    if not values or len(values) < 2:
        return '<span class="nospark">—</span>'

    low, high = min(values), max(values)
    span = (high - low) or abs(high) or 1.0
    n = len(values)
    pad = 2

    def x(i):
        return i / (n - 1) * width

    def y(v):
        return height - pad - (v - low) / span * (height - pad * 2)

    def path(start):
        return "".join(
            ("M" if i == start else "L") + "%.1f %.1f" % (x(i), y(values[i]))
            for i in range(start, n))

    recent = max(0, n - 20)
    zero = ""
    if low < 0 < high:
        zero = '<line class="zl" x1="0" y1="%.1f" x2="%d" y2="%.1f"/>' % (
            y(0), width, y(0))

    return (
        '<svg class="sk" viewBox="0 0 %d %d" preserveAspectRatio="none" '
        'role="img" aria-label="近 %d 個觀測走勢，區間 %.4g 至 %.4g">'
        '%s<path class="sl" d="%s"/><path class="sr %s" d="%s"/>'
        '<circle class="sh %s" cx="%.1f" cy="%.1f" r="2.2"/></svg>'
        % (width, height, n, low, high, zero, path(0),
           _tcls(status), path(recent), _tcls(status), x(n - 1), y(values[-1])))


def _track_bar(track):
    """閾值帶畫成一條軌道，直線是現在的位置。"""
    if not track or not track.get("segments"):
        return ""
    segments = "".join(
        '<i class="bg-%s" style="width:%.2f%%"></i>'
        % (_STATUS_CLASS.get(seg["status"], "unknown"), seg["width_pct"])
        for seg in track["segments"])
    return ('<span class="bandbar">%s<b style="left:calc(%.2f%% - 1px)"></b></span>'
            % (segments, track["marker_pct"]))


def _gauges(snapshot):
    rows = []
    by_tier = {}
    for indicator in snapshot["indicators"]:
        if indicator["hidden"]:
            continue
        by_tier.setdefault(indicator["tier"], []).append(indicator)

    series = snapshot.get("_series") or {}
    for tier in sorted(by_tier):
        title = snapshot["tiers"].get(tier, {}).get("title") or "TIER %d" % tier
        rows.append('      <tr class="tier"><td colspan="%d">%s</td></tr>'
                    % (_GAUGE_COLUMNS, _esc(title)))
        for indicator in by_tier[tier]:
            change = ('<span class="chg">%s</span>' % _esc(indicator["change_display"])) \
                if indicator["change_display"] else ""
            # 抓不到，跟抓到了但資料本身太舊，是兩件不同的事；讀者要的提示
            # 是同一個：這格的數字不是最新的。過期門檻按各指標宣告的頻率算
            # （evaluate.stale_limit_for），月頻的用日頻的尺去量會天天喊。
            if not indicator["fetch_ok"]:
                stale = ' <span class="stale">STALE</span>'
            elif indicator.get("stale"):
                stale = ' <span class="stale" title="%s，超過 %d 天未更新">+%dD</span>' % (
                    _esc(indicator["freq"] or "—"), indicator.get("stale_limit", 0),
                    indicator["stale_days"])
            else:
                stale = ""
            source_text = " · ".join(t for t in (indicator["freq"],
                                                  indicator["source_label"]) if t)
            key = indicator["key"]
            explain = indicator.get("explain") or {}
            rows.append(
                '      <tr id="g-%s"%s>\n'
                '        <td class="k" title="%s"><button class="exb" type="button" '
                'aria-expanded="false" aria-controls="ex-%s">%s</button>%s</td>\n'
                '        <td class="v %s">%s%s</td>\n'
                '        <td class="sp">%s<span class="rg">%s</span></td>\n'
                '        <td class="bd">%s</td>\n'
                '        <td class="st %s">%s%s</td>\n'
                '        <td class="dt">%s%s</td>\n'
                '        <td class="src">%s</td>\n'
                '      </tr>\n%s' % (
                    _esc(key),
                    ' class="ext"' if indicator["ext"] else "",
                    # 收合時滑過名稱就看得到一句話；點開才是完整說明
                    _esc(explain.get("what") or indicator["note"]),
                    _esc(key), _esc(indicator["label"]),
                    " ⭐" if indicator["star"] else "",
                    _tcls(indicator["status"]), _esc(indicator["display"]), change,
                    _sparkline((series.get(key) or {}).get("values"),
                               indicator["status"]),
                    _esc(indicator.get("range_text", "")),
                    _track_bar(indicator.get("track")),
                    _tcls(indicator["status"]), _mark(indicator["status"]),
                    _esc(indicator["status_label"]),
                    _esc(indicator["date"] or "—"), stale,
                    _esc(source_text),
                    _explain_row(indicator)))

    return (
        '<section>\n'
        '  <div class="shead"><h3>指標盤</h3>'
        '<span class="anno">GAUGES · TIER 1–5</span>'
        '<span class="anno">SECTION B</span></div>\n'
        '  <p class="lede note-only">標記 <strong>＋</strong> 者為原始十項之外的擴充格。'
        '分兩層使用：<strong>盤中引信</strong>（每日、設單日變動警報）'
        '＝ USD/JPY 單日 %%、10Y／30Y 單日 bps、VIX、MOVE、WTI；'
        '<strong>慢燈</strong>（每週）＝ SOFR−IORB、準備金、TGA、失業金。</p>\n'
        '  <div class="wrap">\n'
        '  <table>\n'
        '    <thead><tr><th>指標 <span class="exhint">▸ 點名稱看說明</span></th>'
        '<th>最新</th><th>走勢 · 區間位置</th>'
        '<th>閾值帶</th><th>燈號</th>'
        '<th>資料日</th><th>來源</th></tr></thead>\n'
        '    <tbody>\n%s\n    </tbody>\n'
        '  </table>\n  </div>\n'
        '</section>' % "\n".join(rows))


# 指標盤的欄數。說明列與層級標題列都用它橫跨整張表；增減表頭的欄位時要跟著
# 改（測試會拿表頭的 <th> 數來對）。
_GAUGE_COLUMNS = 7


def _explain_row(indicator):
    """指標列底下的說明列，預設收合，點名稱展開。

    「現在」那一行把這一列的數字翻成一句話（站在哪一帶、離下一個門檻多遠、
    在自己歷史區間的哪裡）；下面三段是給入門讀者的白話，最後是門檻原文與
    技術註記——原本的「註記」欄併進來，表格少一欄，手機上少捲一段。
    """
    explain = indicator.get("explain") or {}
    now = [indicator["display"]]
    if indicator["status"] not in ("unknown", "info"):
        now.append(indicator["status_label"])
    now += [t for t in (indicator.get("distance_text"), indicator.get("range_text")) if t]
    parts = [("現在", " · ".join(now), "now")]
    parts += [(label, explain.get(field), "")
              for label, field in (("這是什麼", "what"), ("為什麼要看", "why"),
                                   ("怎麼讀", "read"))]
    parts += [("門檻", indicator.get("threshold_text"), "mono"),
              ("註記", indicator.get("note"), "soft")]
    items = "".join(
        '<dt>%s</dt><dd%s>%s</dd>' % (_esc(label), ' class="%s"' % cls if cls else "", _esc(text))
        for label, text, cls in parts if text)
    return ('      <tr class="ex" id="ex-%s"><td colspan="%d">'
            '<dl class="exd">%s</dl></td></tr>' % (
                _esc(indicator["key"]), _GAUGE_COLUMNS, items))


_STEP_KIND = {
    "peak": "見頂", "credit": "信用", "low": "低點", "bounce": "反彈",
    "policy": "政策", "yen": "日圓", "recover": "收復",
}


def _precedents(chain):
    """歷史先例：這條鏈實際走完時的形狀。

    重點不是跌了幾趴，而是各節點出現的順序——同一條鏈裡，日圓可能是
    第一幕（2024，領先訊號）也可能是最後一幕（1998，落後到只剩一天）。
    """
    if not chain.get("precedents"):
        return ""

    blocks = []
    for case in chain["precedents"]:
        steps = []
        for step in case.get("steps", []):
            kind = step.get("kind", "")
            steps.append(
                '          <div class="pstep k-%s">\n'
                '            <span class="pw">%s</span>\n'
                '            <span class="pk">%s</span>\n'
                '            <span class="pl">%s</span>\n'
                '            <span class="pd">%s</span>\n'
                '          </div>' % (
                    _esc(kind), _esc(step.get("week", "")),
                    _esc(_STEP_KIND.get(kind, "")), _esc(step.get("label", "")),
                    _esc(step.get("date", ""))))

        blocks.append(
            '      <div class="pcase">\n'
            '        <div class="phd">\n'
            '          <h5>%s</h5>\n'
            '          <span class="pv %s">%s</span>\n'
            '        </div>\n'
            '        <dl class="pmeta">\n'
            '          <dt>日圓在第幾幕</dt><dd class="t-press">%s</dd>\n'
            '          <dt>形狀</dt><dd>%s</dd>\n'
            '          <dt>長度</dt><dd>%s</dd>\n'
            '          <dt>幅度</dt><dd>%s</dd>\n'
            '        </dl>\n'
            '        <div class="psteps">\n%s\n        </div>\n'
            '        <p class="plesson">%s</p>\n'
            '      </div>' % (
                _esc(case.get("name", "")), _tcls(case.get("severity", "watch")),
                _esc(case.get("verdict", "")), _esc(case.get("yen_act", "")),
                _esc(case.get("shape", "")), _esc(case.get("length", "")),
                _esc(case.get("outcome", "")), "\n".join(steps),
                _esc(case.get("lesson", ""))))

    return (
        '      <div class="precedents">\n'
        '        <div class="anno">歷史上這條鏈走完的樣子 · 看順序，不看跌幅</div>\n'
        '%s\n      </div>' % "\n".join(blocks))


def _chains(snapshot):
    blocks = []
    for chain in snapshot["chains"]:
        nodes = []
        for node in chain["nodes"]:
            state = node["state"]
            flag = ""
            if state in ("live", "armed", "unknown"):
                flag = '          <span class="flag">%s</span>\n' % {
                    "live": "LIVE", "armed": "ARMED", "unknown": "NO DATA"}[state]
            jump = ' data-jump="%s" tabindex="0" role="button"' % _esc(node["jump"]) if node["jump"] else ""
            nodes.append(
                '        <div class="node %s"%s>\n%s'
                '          <span class="step">%s</span>\n'
                '          <span class="lbl">%s</span>\n'
                '          <span class="cond">%s</span>\n'
                '        </div>' % (state, jump, flag, _esc(node["step"]),
                                    _esc(node["label"]), _esc(node["cond"])))

        blocks.append(
            '    <div class="chain">\n'
            '      <div class="chain-hd">\n'
            '        %s\n'
            '        <h4>%s</h4>\n'
            '        <span class="state %s">%s</span>\n'
            '        <span class="cnt">%d / %d 節點已觸發</span>\n'
            '      </div>\n'
            '      <div class="run">\n%s\n      </div>\n'
            '      <p class="chain-note note-only">%s</p>\n'
            '%s'
            '    </div>' % (
                _mark(chain["status"]), _esc(chain["title"]),
                _tcls(chain["status"]), _esc(chain["state"]),
                chain["live"], chain["total"], "\n".join(nodes), _esc(chain["note"]),
                _precedents(chain)))

    return (
        '<section>\n'
        '  <div class="shead"><h3>邏輯傳導鏈</h3>'
        '<span class="anno">TRANSMISSION · 壓力走到第幾步</span>'
        '<span class="anno">SECTION C</span></div>\n'
        '  <p class="lede note-only">每條鏈是一條實際的傳導路徑。'
        '<strong>實線橘框＝該節點條件目前已成立；虛線＝尚未觸發。</strong>'
        '價值不在預測哪根引信會被點燃，而在看出壓力沿著哪條路走到了第幾步。'
        '點擊已觸發節點可跳至對應指標。</p>\n'
        '  <div class="chains">\n%s\n  </div>\n'
        '</section>' % "\n".join(blocks))


_RESULT_TEXT = {"hit": "提前預警成功", "miss": "誤報", "pending": "觀察中",
                "concurrent": "確認（亮起時股市已在跌）"}


def _terms_text(terms):
    if not terms:
        return "規則無法拆解"
    joiner = " 且 " if terms["mode"] == "all" else " 或 "
    return joiner.join("%s %s（%s）" % (t["label"], t["current_text"], t["rule_text"])
                       for t in terms["terms"])


def _early_warning(snapshot):
    """預警層：速度與背離。完整的回測紀錄放在這裡，包括誤報——工程視圖不
    挑好看的給人看。"""
    ew = snapshot.get("early_warning")
    if not ew:
        return ""
    rows = []
    for signal in ew["signals"]:
        state = signal["state"]
        mark, cls = (("● 亮", "t-watch") if state is True
                     else ("— 未知", "t-unknown") if state is None else ("○", "t-ok"))
        rows.append(
            '      <tr><td class="k">%s</td><td class="%s">%s</td><td>%s</td>'
            '<td class="dt">%s</td><td class="note note-only">%s</td></tr>' % (
                _esc(signal["code"]), cls, mark, _esc(_terms_text(signal["terms"])),
                _esc(signal["since"] or "—"), _esc(signal["desc"])))

    record = ew["record"]
    episodes = []
    for e in reversed(record["episodes"]):
        result = _RESULT_TEXT.get(e["result"], e["result"])
        if e["result"] == "hit":
            result += "：%d 個交易日後（%s）" % (e["lead"], e["hit_date"])
        elif e["result"] == "pending":
            result += "：已過 %d／%d 個交易日" % (e["elapsed"], record["window"])
        episodes.append('      <tr><td class="dt">%s</td><td class="dt">%s</td><td>%d</td>'
                        '<td class="%s">%s</td></tr>' % (
                            _esc(e["start"]), "進行中" if e["ongoing"] else _esc(e["end"]),
                            e["peak"], "t-watch" if e["result"] == "hit" else "", _esc(result)))
    summary = record["summary"]
    head = ("預警 <b>%d</b>／%d · 自 %s 起（第 %d 個交易日）" % (
        ew["count"], ew["total"], _esc(ew["since"]), ew["days"]) if ew["active"] else
        "預警 <b>%s</b>／%d · 未啟動（要 %d 條）" % (
            "—" if ew["count"] is None else ew["count"], ew["total"], ew["min_signals"]))
    return (
        '<section>\n'
        '  <div class="shead"><h3>預警</h3>'
        '<span class="anno">EARLY WARNING · 速度與背離，比門檻早</span>'
        '<span class="anno">SECTION W</span></div>\n'
        '  <p class="lede note-only">水位型的引信要等越過門檻才亮，本質上是確認。這一層看變化的'
        '速度、信用和股市有沒有走散。門檻都在 rules.json 的 early_warning，是整數，沒有拿過去的'
        '資料去調。回測用同一套公式重跑整段歷史：亮起時%s才算預警；之後 %d 個交易日內%s算成功。'
        '信用利差的實際公布比資料日期晚 1–2 天，回測沒有扣掉這段時差。</p>\n'
        '  <div class="ew-head %s">%s</div>\n'
        '  <div class="wrap"><table>\n'
        '    <thead><tr><th>訊號</th><th>狀態</th><th>現在（門檻）</th><th>自</th>'
        '<th class="note note-only">意義</th></tr></thead>\n    <tbody>\n%s\n    </tbody>\n  </table></div>\n'
        '  <div class="ew-record">回測紀錄（%s 起）：成功 %d · 誤報 %d · 觀察中 %d · 確認 %d</div>\n'
        '  <div class="wrap"><table>\n'
        '    <thead><tr><th>亮起</th><th>結束</th><th>最多幾條</th><th>結果</th></tr></thead>\n'
        '    <tbody>\n%s\n    </tbody>\n  </table></div>\n'
        '</section>' % (
            _esc(record["calm_label"]), record["window"], _esc(record["outcome_label"]),
            "t-watch" if ew["active"] else "t-ok", head,
            "\n".join(rows), _esc(record["from"] or "—"), summary["hit"], summary["miss"],
            summary["pending"], summary["concurrent"], "\n".join(episodes)))


def _proximity_bar(proximity):
    """距該階還有多遠：左端＝平常，右端紅線＝觸發。與公開版同一份資料，
    但這裡是伺服器端畫的——工程視圖在關掉 JS 時也要完整。"""
    if proximity is None or proximity.get("position") is None:
        reason = "規則無法換算成刻度" if proximity is None else "資料不足，無法換算"
        return '<span class="nbar dead" title="%s"></span>' % reason
    gauges = proximity["gauges"]
    joiner = " 且 " if proximity["mode"] == "all" else " 或 "
    detail = joiner.join("%s %s → %s" % (g["label"], g["current_text"], g["trigger_text"])
                         for g in gauges)
    position = max(0.0, min(1.0, proximity["position"]))
    return '<span class="nbar" title="%s"><b class="%s" style="left:%.0f%%"></b></span>' % (
        _esc(detail), "hit" if position >= 1 else "", position * 100)


def _breadth_line(snapshot):
    breadth = snapshot.get("breadth")
    if not breadth or not breadth.get("now"):
        return ""
    now, then = breadth["now"], breadth.get("then")
    text = "整盤亮燈 <b>%d</b>／%d（警報 %d · 明確壓力 %d · 警示 %d）" % (
        now["lit"], now["rated"], now["alarm"], now["press"], now["watch"])
    if then:
        text += " · %d 天前（%s）%d／%d" % (
            breadth["days"], _esc(breadth["then_date"]), then["lit"], then["rated"])
    return '  <div class="breadth-line">%s</div>\n' % text


def _ladder(snapshot):
    rows = []
    for rung in snapshot["ladder"]:
        above = rung["level"] > snapshot["level"] and "proximity" in rung
        rows.append(
            '    <div class="rung%s">\n'
            '      <div class="lv">%d</div>\n'
            '      <div><h4>%s</h4></div>\n'
            '      <div class="sig">%s</div>\n'
            '      <div class="rd %s">%s%s</div>\n'
            '    </div>' % (
                " here" if rung["here"] else "", rung["level"], _esc(rung["title"]),
                _esc(rung["signal"]),
                "t-press" if rung["here"] else "t-ok",
                "◀ 你在這裡" if rung["here"] else _esc(rung["readout"] or "未到"),
                _proximity_bar(rung["proximity"]) if above else ""))

    return (
        '<section>\n'
        '  <div class="shead"><h3>升級階梯</h3>'
        '<span class="anno">ESCALATION · 現在在第幾階</span>'
        '<span class="anno">SECTION D</span></div>\n'
        '  <p class="lede note-only">「危機」有幾個標誌：資金斷裂、信用擴張、被迫去槓桿、'
        '相關性衝到 1。階梯由下方規則自動判定，取最高成立者。'
        '每階右側的刻度是「離觸發還有多遠」：左端＝平常（近兩年中位數，或同一種變動的'
        '典型幅度），紅線＝觸發。</p>\n'
        '%s'
        '  <div class="ladder">\n%s\n  </div>\n'
        '</section>' % (_breadth_line(snapshot), "\n".join(rows)))


def _tripwires(snapshot):
    cards = []
    for wire in snapshot["tripwires"]:
        if wire["state"] is True:
            cls, state_text = " fired", "已觸發"
        elif wire["state"] is None:
            cls, state_text = " unknown", "資料不足"
        else:
            cls, state_text = "", "未觸發"
        cards.append(
            '    <div class="wire%s">\n'
            '      <div class="anno">%s</div>\n'
            '      <span class="st %s">%s</span>\n'
            '      <code>%s</code>\n'
            '      <p>%s</p>\n'
            '    </div>' % (
                cls, _esc(wire["group"]),
                "t-alarm" if wire["state"] is True else ("t-unknown" if wire["state"] is None else "t-ok"),
                state_text, _esc(wire["code"]), _esc(wire["desc"])))

    return (
        '<section>\n'
        '  <div class="shead"><h3>升級觸發器</h3>'
        '<span class="anno">TRIPWIRES · 任一成立即重新評估</span>'
        '<span class="anno">SECTION E</span></div>\n'
        '  <p class="lede note-only">這幾條是獨立條件，不需同時成立。'
        '前三條是「長債重定價 → 真危機」的升級訊號；後幾條是盤中引信。</p>\n'
        '  <div class="wires">\n%s\n  </div>\n'
        '</section>' % "\n".join(cards))


def _footer(snapshot):
    failures = [i for i in snapshot["indicators"] if not i["fetch_ok"] and not i["hidden"]]
    failure_items = "".join(
        "<li>%s — %s</li>" % (_esc(i["label"]), _esc(i["fetch_detail"] or "未知原因"))
        for i in failures) or "<li>本次全部指標抓取正常。</li>"

    notes = "".join("<li>%s</li>" % _esc(n) for n in snapshot.get("data_notes", [])) \
        or "<li>—</li>"

    watch = []
    for chain in snapshot["chains"]:
        nxt = next((n for n in chain["nodes"] if n["state"] != "live"), None)
        if nxt:
            watch.append("<li>%s 的下一個節點：%s（%s）</li>"
                         % (_esc(chain["title"].split("—")[0].strip()),
                            _esc(nxt["label"]), _esc(nxt["cond"])))

    return (
        '<footer>\n'
        '  <div class="cols">\n'
        '    <div><h5>本次抓取狀況</h5><ul>%s</ul></div>\n'
        '    <div><h5>已知資料坑</h5><ul>%s</ul></div>\n'
        '    <div><h5>下次檢查重點</h5><ul>%s</ul></div>\n'
        '  </div>\n'
        '  <p class="disc">本表由 scan.py 自動產生（掃描時間 %s）。'
        '數值取自公開資料源並可能有時間落差或修正，不構成投資建議。'
        '閾值需隨 regime 校準；判定為「重定價」不代表不會升級，'
        '只代表升級所需的條件目前尚未成立。</p>\n'
        '</footer>' % (failure_items, notes, "".join(watch) or "<li>—</li>",
                       _esc(snapshot["scan_time"])))


_SCRIPT = """
(function(){
  document.querySelectorAll('.node[data-jump]').forEach(function(n){
    function go(){
      var t=document.getElementById(n.dataset.jump);
      if(!t) return;
      document.querySelectorAll('tr.hl').forEach(function(r){r.classList.remove('hl')});
      t.classList.add('hl');
      t.scrollIntoView({behavior:'smooth',block:'center'});
    }
    n.addEventListener('click',go);
    n.addEventListener('keydown',function(e){
      if(e.key==='Enter'||e.key===' '){e.preventDefault();go();}
    });
  });

  // 指標說明：每一列各自收合。狀態記在說明列的 class 與按鈕的
  // aria-expanded，不靠 body 上的總開關——總開關只負責「全部打開／全部收起」，
  // 打開之後仍可以一列一列收。
  var exbs=document.querySelectorAll('.exb');
  function setRow(b,open){
    var row=document.getElementById(b.getAttribute('aria-controls'));
    if(!row) return;
    row.classList.toggle('open',open);
    b.setAttribute('aria-expanded',open?'true':'false');
    var src=b.closest('tr');
    if(src) src.classList.toggle('xo',open);
  }
  exbs.forEach(function(b){
    b.addEventListener('click',function(){
      setRow(b,b.getAttribute('aria-expanded')!=='true');
    });
  });

  var KEY='lrc-show-notes';
  var btn=document.getElementById('toggle-notes');
  function apply(on){
    document.body.classList.toggle('show-notes',on);
    exbs.forEach(function(b){setRow(b,on);});
    if(btn)btn.textContent=on?'隱藏說明':'顯示說明';
  }
  var saved=null;
  try{saved=localStorage.getItem(KEY);}catch(e){}
  apply(saved==='1');
  if(btn)btn.addEventListener('click',function(){
    var on=!document.body.classList.contains('show-notes');
    apply(on);
    try{localStorage.setItem(KEY,on?'1':'0');}catch(e){}
  });
})();
"""


def render_html(snapshot, changes, series=None):
    if series is not None:
        snapshot = dict(snapshot, _series=series)
    body = "\n\n".join([
        _header(snapshot),
        _verdict(snapshot),
        _early_warning(snapshot),
        _changes(snapshot, changes),
        _crowding(snapshot),
        _gauges(snapshot),
        _chains(snapshot),
        _ladder(snapshot),
        _tripwires(snapshot),
        _footer(snapshot),
    ])
    return (
        '<!DOCTYPE html>\n<html lang="zh-Hant">\n<head>\n'
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<meta name="theme-color" content="#0B0E13">\n'
        '<title>系統壓力盤 — 流動性與尾部風險監測 %s</title>\n'
        '<style>\n%s\n</style>\n</head>\n<body>\n<div class="sheet">\n\n%s\n\n</div>\n'
        '<script>%s</script>\n</body>\n</html>\n'
        % (_esc(snapshot["scan_time"][:10]), _read_css(), body, _SCRIPT))
