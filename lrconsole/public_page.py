"""公開版總覽頁：給沒讀過原始文件的人看「現在到底是什麼情況」。

與 render.py 的分工：
  render.py      → console.html，密度優先，給已經懂這套框架的人
  public_page.py → index.html，可讀性優先，先講結論再給數字

資料是動態載入的：頁面開啟時 fetch latest.json 與 series.json，所以即使
瀏覽器快取了 HTML，看到的仍是最新一次掃描。fetch 失敗（例如用 file://
開啟）就退回建置時內嵌的那份，頁面永遠不會空白。

嚴重度用 1–4 格的方塊表示，不是只靠顏色。顏色只做強化，格數與文字標籤
才是真正在傳遞嚴重度的通道。

深色底的四個狀態色是用 dataviz 驗證腳本挑的，不是目測：底色 #0B0E13 上，
相鄰兩級在紅綠色盲下最小 ΔE 11.4（正常視覺 15.3），紅色對比 5.42:1，小字也
夠。最難分的是橘（明確壓力）與紅（警報）——紅色因此往洋紅偏，讓它在色盲
模擬下往藍灰走、跟橘拉開，而不是只靠明度差。
"""

import html
import json

__all__ = ["render_public_html", "build_series_payload", "TILE_KEYS"]

# 首屏的六格。挑選標準：一層挑一個最有代表性的，加上兩根盤中引信。
TILE_KEYS = ["sofr_iorb", "hy_oas", "y30", "vix", "move", "usdjpy"]

SPARK_KEYS = TILE_KEYS + ["ccc_oas", "y10", "slope_2s30s", "rrp", "dxy", "term_premium"]

_STATUS_TEXT = {"ok": "正常", "watch": "警示", "press": "明確壓力",
                "alarm": "警報", "unknown": "無資料", "info": "僅記錄"}


def _esc(text):
    return html.escape(str(text if text is not None else ""), quote=True)


def build_series_payload(series_map, keys=None, points=180):
    """給火花線用的精簡序列。只送畫得到的部分，不送整份歷史。"""
    keys = keys or SPARK_KEYS
    payload = {}
    for key in keys:
        series = series_map.get(key)
        if not series:
            continue
        trimmed = series.trimmed(points)
        payload[key] = {
            "dates": trimmed.dates,
            "values": [round(v, 6) for v in trimmed.values],
        }
    return payload


_CSS = """
/* 深色主題。所有顏色都在這裡，下面的規則只用變數——連半透明的底色也是，
   換主題只要改這一塊。 */
:root{
  color-scheme:dark;
  --paper:#0B0E13; --paper-2:#1B212B; --card:#12161D;
  --ink:#E6EAF0; --ink-soft:#A3AEBF; --ink-faint:#7C889A;
  --rule:#252C37; --rule-hard:#3A4452;
  --ok:#4C9F72; --watch:#F7CF55; --press:#EE8536; --alarm:#E95078; --dead:#7A8494;
  --grid:rgba(255,255,255,.028);
  --tint-watch:rgba(247,207,85,.10); --tint-press:rgba(238,133,54,.13);
  --tint-alarm:rgba(233,80,120,.12);
  --mono: ui-monospace,"SF Mono","Cascadia Mono","Roboto Mono",Menlo,Consolas,monospace;
  --sans: "Noto Sans TC","PingFang TC","Microsoft JhengHei","Hiragino Sans TC",system-ui,sans-serif;
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;background:var(--paper)}
body{
  margin:0;background:var(--paper);color:var(--ink);
  font-family:var(--sans);font-size:16px;line-height:1.65;
  background-image:
    repeating-linear-gradient(0deg,transparent 0 39px,var(--grid) 39px 40px),
    repeating-linear-gradient(90deg,transparent 0 39px,var(--grid) 39px 40px);
}
.wrap{max-width:1080px;margin:0 auto;padding:0 20px 90px}
.anno{font-family:var(--mono);font-size:10.5px;letter-spacing:.16em;text-transform:uppercase;
  color:var(--ink-soft);font-weight:600}
.num{font-family:var(--mono);font-variant-numeric:tabular-nums}
a{color:var(--ink)}

/* ---------- 頁首 ---------- */
header{border-bottom:1.5px solid var(--ink);padding:30px 0 16px;margin-bottom:0}
.masthead{display:flex;justify-content:space-between;align-items:flex-end;gap:20px;flex-wrap:wrap}
h1{font-family:var(--mono);font-size:clamp(20px,3vw,29px);font-weight:700;
  letter-spacing:-.02em;margin:6px 0 0;line-height:1.15}
.stamp{text-align:right;line-height:1.85;white-space:nowrap}
.stamp .live{display:inline-flex;align-items:center;gap:6px;color:var(--ok);font-weight:700}
/* 完整版入口：放在頁首而不是首屏底部——手機上首屏有 1200px 高，放底部就
   掉到第一個畫面外了。它在 .stamp（anno 樣式）裡，所以字型與大小寫要重設。 */
.tofull{display:inline-flex;flex-direction:column;align-items:flex-end;gap:1px;margin-top:10px;
  padding:7px 12px;border:1.5px solid var(--ink);background:var(--card);color:var(--ink);
  text-decoration:none;text-transform:none;letter-spacing:normal;line-height:1.35}
.tofull b{font-family:var(--sans);font-size:13.5px;font-weight:700}
.tofull span{font-family:var(--mono);font-size:10px;color:var(--ink-soft)}
.tofull:hover,.tofull:focus-visible{background:var(--ink);color:var(--paper)}
.tofull:hover span,.tofull:focus-visible span{color:var(--paper)}
.dot{width:7px;height:7px;border-radius:50%;background:var(--ok);flex:none}
@media (prefers-reduced-motion:no-preference){.dot{animation:pulse 2.4s ease-in-out infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.35}}}

/* ---------- 結論 ---------- */
.verdict{padding:34px 0 30px;border-bottom:1px solid var(--rule)}
.hero{font-size:clamp(15px,1.6vw,17px);color:var(--ink-soft);margin:0 0 6px}
.hero-n{font-family:var(--sans);font-size:clamp(46px,8vw,74px);font-weight:700;
  line-height:1;letter-spacing:-.03em;display:block;margin:2px 0 8px}
.hero-title{font-size:clamp(19px,2.6vw,26px);font-weight:700;line-height:1.35;
  margin:0 0 14px;max-width:24ch}
.verdict p{margin:0 0 10px;max-width:66ch;color:var(--ink-soft);font-size:15px}
.verdict-grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.15fr);gap:38px}
@media(max-width:800px){.verdict-grid{grid-template-columns:1fr;gap:24px}}

/* ---------- 升級階梯量表：現在第幾階，一眼看懂 ---------- */
.lmeter{display:flex;gap:4px;margin-top:20px;max-width:420px}
.lstep{flex:1;text-align:center;min-width:0}
.lstep i{display:block;height:11px;background:var(--paper-2);border:1px solid var(--rule)}
.lstep em{font-family:var(--mono);font-style:normal;font-size:10px;letter-spacing:.06em;
  color:var(--ink-faint);margin-top:5px;display:block;white-space:nowrap}
.lstep.past i{background:var(--rule)}
.lstep.here i{background:currentColor;border-color:currentColor}
.lstep.here em{color:currentColor;font-weight:700}

/* ---------- 預警：五格，亮幾格一眼看得到。亮／暗是明度差，色盲也分得出來 ---------- */
.ewbox{margin:16px 0 22px;max-width:460px}
.ewrow{display:flex;gap:4px}
.ewc{flex:1;min-width:0;text-align:center}
.ewc i{display:block;height:14px;background:var(--paper-2);border:1px solid var(--rule)}
.ewc.on i{background:var(--watch);border-color:var(--watch)}
.ewc.unk i{background:repeating-linear-gradient(90deg,var(--paper-2) 0 4px,transparent 4px 8px)}
.ewc em{display:block;font-family:var(--mono);font-style:normal;font-size:10px;color:var(--ink-faint);
  margin-top:5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ewc.on em{color:var(--watch);font-weight:700}
.ewrec{font-family:var(--mono);font-size:10.5px;color:var(--ink-soft);margin-top:8px;line-height:1.5}
/* 窄螢幕整段「→ 成功…」一起換行，不要把最後一個數字孤零零擠到下一行 */
.ewrec span{white-space:nowrap}

/* ---------- 距下一階：左端＝平常，右端（紅線）＝觸發 ---------- */
.lnext{margin-top:22px;max-width:460px}
.nrow{display:grid;grid-template-columns:96px minmax(0,1fr);gap:3px 10px;align-items:center;
  padding:7px 0;border-bottom:1px solid var(--rule)}
.nrow .nl{font-size:12.5px;font-weight:600;white-space:nowrap}
.nrow .nv{grid-column:2;font-family:var(--mono);font-size:10.5px;color:var(--ink-soft);line-height:1.4}
.nrail{position:relative;display:block;height:6px;background:var(--paper-2)}
.nrail::after{content:"";position:absolute;right:0;top:-3px;width:2px;height:12px;background:var(--alarm)}
.nrail b{position:absolute;top:50%;transform:translate(-50%,-50%);width:11px;height:11px;
  border-radius:50%;background:currentColor;color:var(--ink);border:2px solid var(--paper)}
.nrail b.t-alarm{color:var(--alarm)}
.nrail.dead{background:repeating-linear-gradient(90deg,var(--paper-2) 0 4px,transparent 4px 8px)}
.nrail.dead::after{display:none}
.rung .rprox{width:132px;margin:7px 0 2px auto}

/* ---------- 整盤亮燈：同一階也有輕重。方塊數是主通道，顏色只做強化 ---------- */
.breadth{margin-bottom:24px}
.brow{display:grid;grid-template-columns:44px auto minmax(0,1fr);gap:10px;align-items:center;padding:4px 0}
.brow .bl{font-family:var(--mono);font-size:10.5px;color:var(--ink-soft)}
.bsq{display:flex;flex-wrap:wrap;gap:2px}
.bsq i{display:block;width:9px;height:14px;background:var(--paper-2);border:1px solid var(--rule)}
.bsq i.alarm{background:var(--alarm);border-color:var(--alarm)}
.bsq i.press{background:var(--press);border-color:var(--press)}
.bsq i.watch{background:var(--watch);border-color:var(--watch)}
.brow .bn{font-family:var(--mono);font-size:11.5px;color:var(--ink-soft);white-space:nowrap}
.brow .bn b{font-size:15px;color:var(--ink)}
.brow.then .bsq{opacity:.6}

/* ---------- 壓力分布：點的位置＝指標在自己近兩年區間的百分位 ---------- */
.paxis{display:flex;justify-content:space-between;font-family:var(--mono);font-size:9.5px;
  color:var(--ink-faint);letter-spacing:.08em;margin:10px 0 4px;padding-left:136px}
.pex{border-bottom:1px solid var(--rule)}
.prow{display:grid;grid-template-columns:128px minmax(0,1fr) 30px;gap:8px;align-items:center;
  padding:7px 0}
.prow .pl{font-size:12.5px;font-weight:600;line-height:1.3}
/* 每一列都能點開看白話說明。三角形放在名稱前面，跟控制盤的指標盤同一個記號 */
details.pex summary{cursor:pointer;list-style:none}
details.pex summary::-webkit-details-marker{display:none}
details.pex .pl::before{content:"▸ ";color:var(--ink-faint);font-size:10px}
details.pex[open] .pl::before{content:"▾ ";color:var(--ink)}
details.pex summary:hover .pl{color:var(--ink);text-decoration:underline dotted var(--ink-faint)}
details.pex summary:focus-visible{outline:1px solid var(--ink-soft);outline-offset:2px}
details.pex .xpd{margin:2px 0 12px;padding-left:12px;border-left:2px solid var(--rule-hard)}
.prow .pl i{display:block;font-style:normal;font-family:var(--mono);font-size:9.5px;
  color:var(--ink-faint);letter-spacing:.05em}
.prail{position:relative;height:6px;background:var(--paper-2)}
.pmid{position:absolute;left:50%;top:-2px;width:1px;height:10px;background:var(--rule-hard)}
.prail b{position:absolute;top:50%;transform:translate(-50%,-50%);width:11px;height:11px;
  border-radius:50%;background:currentColor;border:2px solid var(--paper)}
.ppct{font-family:var(--mono);font-size:11px;color:var(--ink-soft);text-align:right}
details.prose{margin-top:16px}
details.prose summary{cursor:pointer;font-family:var(--mono);font-size:10.5px;
  letter-spacing:.12em;text-transform:uppercase;color:var(--ink-soft);font-weight:600;
  list-style:none}
details.prose summary::-webkit-details-marker{display:none}
details.prose summary::before{content:"▸ "}
details.prose[open] summary::before{content:"▾ "}
details.prose summary:hover{color:var(--ink)}

/* ---------- 廣告位 ---------- */
.adbox{border-top:1px solid var(--rule);border-bottom:1px solid var(--rule);
  padding:14px 0 16px;margin:34px 0;text-align:center;min-height:120px}
.adbox>.anno{display:block;margin-bottom:10px;color:var(--ink-faint)}
.adbox ins{margin:0 auto}

/* ---------- 嚴重度格 ---------- */
.sev{display:inline-flex;gap:2px;vertical-align:-1px}
.sev i{width:6px;height:13px;background:var(--rule);display:block}
.sev.s1 i:nth-child(-n+1),.sev.s2 i:nth-child(-n+2),
.sev.s3 i:nth-child(-n+3),.sev.s4 i:nth-child(-n+4){background:currentColor}
.t-ok{color:var(--ok)} .t-watch{color:var(--watch)} .t-press{color:var(--press)}
.t-alarm{color:var(--alarm)} .t-unknown{color:var(--dead)} .t-info{color:var(--ink-faint)}

/* ---------- 五層 ---------- */
.tiers{display:grid;grid-template-columns:repeat(5,1fr);border-top:1px solid var(--rule)}
.tier{border-left:1px solid var(--rule);padding:16px 14px 18px}
.tier:first-child{border-left:0}
.tier .st{display:flex;align-items:center;gap:8px;margin:7px 0 3px}
.tier .st b{font-size:16px;font-weight:700}
.tier .rd{font-family:var(--mono);font-size:11.5px;color:var(--ink-soft)}
.tier .plain{font-size:12.5px;color:var(--ink-soft);margin-top:9px;line-height:1.5}
@media(max-width:860px){.tiers{grid-template-columns:1fr 1fr}
.tier{border-left:0;border-top:1px solid var(--rule)}}

/* ---------- 區塊 ---------- */
section{padding-top:46px}
.shead{display:flex;align-items:baseline;gap:14px;border-bottom:1.5px solid var(--ink);
  padding-bottom:8px;flex-wrap:wrap}
.shead h2{font-family:var(--mono);font-size:15px;font-weight:700;margin:0;letter-spacing:.02em}
.shead .anno{margin-left:auto}
.lede{color:var(--ink-soft);font-size:14px;max-width:74ch;margin:14px 0 22px}

/* ---------- 警報卡 ---------- */
.alerts{display:grid;gap:0;border-top:1px solid var(--rule)}
.alert{padding:16px 0 18px;border-bottom:1px solid var(--rule);
  display:grid;grid-template-columns:auto minmax(0,1fr);gap:16px;align-items:start}
.alert.fired{background:var(--tint-alarm);box-shadow:inset 3px 0 0 var(--alarm);
  padding-left:14px}
.alert .badge{font-family:var(--mono);font-size:9.5px;letter-spacing:.13em;font-weight:700;
  text-transform:uppercase;border:1px solid currentColor;padding:3px 7px 2px;white-space:nowrap}
.alert code{font-family:var(--mono);font-size:14px;font-weight:700;display:block;margin-bottom:5px}
.alert p{margin:0;font-size:13.5px;color:var(--ink-soft);max-width:70ch}

/* ---------- 指標卡 ---------- */
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(302px,1fr));
  gap:0;border-top:1px solid var(--rule)}
.tile{border-bottom:1px solid var(--rule);border-right:1px solid var(--rule);padding:18px 20px 20px}
.tile:nth-child(3n){border-right:0}
@media(max-width:1000px){.tile:nth-child(3n){border-right:1px solid var(--rule)}
.tile:nth-child(2n){border-right:0}}
@media(max-width:660px){.tile{border-right:0!important}}
.tile .cap{display:flex;align-items:baseline;justify-content:space-between;gap:10px}
.tile .name{font-size:14.5px;font-weight:700}
.tile .val{font-family:var(--sans);font-size:31px;font-weight:700;letter-spacing:-.02em;
  line-height:1.15;margin:8px 0 0}
.tile .delta{font-family:var(--mono);font-size:12px;color:var(--ink-soft);margin-left:9px;
  font-weight:600;letter-spacing:-.01em}
.tile .dist{font-family:var(--mono);font-size:11.5px;margin-top:9px;font-weight:600}
/* 指標說明：預設收合。首屏已經有圖，文字讓想看的人自己點開 */
details.xpl{margin-top:12px;border-top:1px solid var(--rule);padding-top:9px}
details.xpl summary{cursor:pointer;font-family:var(--mono);font-size:10.5px;letter-spacing:.1em;
  color:var(--ink-soft);font-weight:600;list-style:none}
details.xpl summary::-webkit-details-marker{display:none}
details.xpl summary::before{content:"▸ ";color:var(--ink-faint)}
details.xpl[open] summary::before{content:"▾ ";color:var(--ink)}
details.xpl summary:hover{color:var(--ink)}
.xpd{margin:10px 0 0}
.xpd dt{font-family:var(--mono);font-size:9.5px;letter-spacing:.12em;color:var(--ink-faint);
  font-weight:700;margin-top:8px}
.xpd dt:first-child{margin-top:0}
.xpd dd{margin:2px 0 0;font-size:12.5px;line-height:1.6;color:var(--ink-soft)}
.spark{margin-top:12px;position:relative}
.spark svg{display:block;width:100%;height:44px;overflow:visible}
.spark .axis{stroke:var(--rule);stroke-width:1}
.spark .line{fill:none;stroke:var(--ink-faint);stroke-width:2;
  stroke-linejoin:round;stroke-linecap:round}
.spark .recent{fill:none;stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
.spark .head{stroke:var(--paper);stroke-width:2}
.spark .hit{fill:transparent;cursor:crosshair}
.spark .cross{stroke:var(--rule-hard);stroke-width:1;stroke-dasharray:2 2;visibility:hidden}
.spark .cursor{visibility:hidden;stroke:var(--paper);stroke-width:1.5}
.tip{position:absolute;pointer-events:none;background:var(--ink);color:var(--paper);
  font-family:var(--mono);font-size:11px;padding:4px 7px;white-space:nowrap;
  transform:translate(-50%,-100%);opacity:0;transition:opacity .1s;z-index:5}

/* ---------- 閾值軌道 ---------- */
.track{margin-top:11px}
.track .bar{display:flex;height:9px;background:var(--paper-2);position:relative}
.track .seg{height:100%;opacity:.55;flex:none}
.track .seg+.seg{margin-left:1px}
.track .mk{position:absolute;top:-3px;width:2px;height:15px;background:var(--ink)}
.track .lab{display:flex;justify-content:space-between;font-family:var(--mono);
  font-size:9.5px;color:var(--ink-faint);margin-top:4px;letter-spacing:.06em}
.bg-ok{background:var(--ok)} .bg-watch{background:var(--watch)}
.bg-press{background:var(--press)} .bg-alarm{background:var(--alarm)}

/* ---------- 階梯 ---------- */
.ladder{border-top:1px solid var(--rule)}
.rung{display:grid;grid-template-columns:46px minmax(0,1fr) auto;gap:16px;align-items:baseline;
  padding:14px 0;border-bottom:1px solid var(--rule)}
.rung .n{font-family:var(--mono);font-size:21px;font-weight:700;color:var(--rule-hard);line-height:1}
.rung h3{margin:0;font-size:15.5px;font-weight:700}
.rung .sig{font-family:var(--mono);font-size:11.5px;color:var(--ink-soft);margin-top:3px}
.rung .rd{font-family:var(--mono);font-size:11.5px;font-weight:600;text-align:right;white-space:nowrap}
.rung.here{background:var(--tint-press);box-shadow:inset 3px 0 0 var(--press);padding-left:12px}
.rung.here .n{color:var(--press)}

/* ---------- 傳導鏈 ---------- */
.chains{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0;
  border-top:1px solid var(--rule)}
.chain{border-bottom:1px solid var(--rule);border-right:1px solid var(--rule);padding:17px 20px 19px}
.chain:nth-child(2n){border-right:0}
@media(max-width:760px){.chains{grid-template-columns:1fr}.chain{border-right:0}}
.chain .hd{display:flex;align-items:baseline;gap:10px}
.chain h3{margin:0;font-size:15px;font-weight:700;min-width:0}
.chain .cnt{font-family:var(--mono);font-size:11.5px;color:var(--ink-soft);margin-left:auto;
  white-space:nowrap}
.pips{display:flex;gap:3px;margin:11px 0 9px}
.pips span{flex:1;height:7px;background:var(--rule)}
.pips span.on{background:var(--press)}
.chain .nx{font-size:12.5px;color:var(--ink-soft);line-height:1.5}
.chain .nx b{color:var(--ink);font-weight:700}

/* ---------- 歷史先例 ---------- */
.prec{margin-top:13px;border-top:1px solid var(--rule);padding-top:11px}
.prec summary{cursor:pointer;font-family:var(--mono);font-size:10.5px;letter-spacing:.12em;
  text-transform:uppercase;color:var(--ink-soft);font-weight:600;list-style:none}
.prec summary::-webkit-details-marker{display:none}
.prec summary::before{content:"▸ ";color:var(--ink-faint)}
.prec[open] summary::before{content:"▾ "}
.prec summary:hover{color:var(--ink)}
.pcase{margin-top:14px;border-left:2px solid var(--rule-hard);padding-left:13px}
.pcase h4{margin:0;font-size:13.5px;font-weight:700}
.pact{font-family:var(--mono);font-size:11px;font-weight:700;color:var(--press);margin:5px 0 2px}
.pmeta{font-family:var(--mono);font-size:10.5px;color:var(--ink-soft);margin-bottom:9px}
.psteps{border-top:1px solid var(--rule)}
.pstep{display:grid;grid-template-columns:62px minmax(0,1fr);gap:9px;padding:6px 0;
  border-bottom:1px solid var(--rule);font-size:12px;line-height:1.45}
.pstep .pw{font-family:var(--mono);font-size:10px;color:var(--ink-faint);white-space:nowrap}
.pstep.k-yen{background:var(--tint-press);box-shadow:inset 2px 0 0 var(--press);
  padding-left:7px;margin-left:-7px}
.pstep.k-yen .pl{font-weight:700}
.pstep.k-yen .pw{color:var(--press)}
.pstep.k-low .pl{color:var(--alarm)}
.pstep.k-recover .pl{color:var(--ok)}
.plesson{font-size:12px;color:var(--ink-soft);margin:10px 0 0;line-height:1.55}

/* ---------- 說明 ---------- */
.explain{display:grid;grid-template-columns:repeat(auto-fit,minmax(268px,1fr));gap:28px;
  border-top:1px solid var(--rule);padding-top:22px}
.explain h3{font-family:var(--mono);font-size:11px;letter-spacing:.14em;text-transform:uppercase;
  margin:0 0 8px}
.explain p{margin:0 0 10px;font-size:13.5px;color:var(--ink-soft);line-height:1.6}
footer{margin-top:52px;border-top:1.5px solid var(--ink);padding-top:18px;
  font-size:12.5px;color:var(--ink-soft)}
footer a{color:var(--ink-soft)}
.disc{margin-top:18px;padding-top:13px;border-top:1px solid var(--rule);font-size:11.5px}
.err{background:var(--tint-alarm);border-left:3px solid var(--alarm);padding:12px 14px;
  margin:16px 0;font-size:13.5px;display:none}
"""


_JS = r"""
(function () {
  "use strict";

  var STATUS_CLASS = { ok: "ok", watch: "watch", press: "press", alarm: "alarm",
                       unknown: "unknown", info: "info" };
  var SEVERITY_WORD = { 1: "正常", 2: "警示", 3: "明確壓力", 4: "警報" };
  var TILE_KEYS = __TILE_KEYS__;

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function cls(status) { return "t-" + (STATUS_CLASS[status] || "unknown"); }
  function el(id) { return document.getElementById(id); }

  // 指標的白話說明（config/indicators.json 的 explain，跟著快照來）。
  // 舊的快照沒有這個欄位時退回技術註記，不要留一個點開是空的框。
  var EXPLAIN_LABEL = [["what", "這是什麼"], ["why", "為什麼要看"], ["read", "怎麼讀"]];
  function explainList(i) {
    var x = i.explain || {};
    var items = EXPLAIN_LABEL.filter(function (f) { return x[f[0]]; }).map(function (f) {
      return "<dt>" + f[1] + "</dt><dd>" + esc(x[f[0]]) + "</dd>";
    }).join("");
    if (!items && i.note) items = "<dt>說明</dt><dd>" + esc(i.note) + "</dd>";
    return items ? '<dl class="xpd">' + items + "</dl>" : "";
  }

  // 嚴重度：4 格方塊 + 文字。顏色只是強化，格數與標籤才是主要通道，
  // 因為警示與明確壓力在紅綠色盲下幾乎同色。
  function sevMark(severity, status) {
    var n = severity || 0;
    return '<span class="sev s' + n + ' ' + cls(status) + '" role="img" aria-label="嚴重度 '
      + n + ' / 4"><i></i><i></i><i></i><i></i></span>';
  }

  function renderHeader(snap) {
    el("as-of").textContent = snap.data_as_of || "—";
    el("scanned").textContent = (snap.scan_time || "").slice(0, 16).replace("T", " ");
    var fired = (snap.tripwires || []).filter(function (w) { return w.state === true; });
    el("hero-n").textContent = "第 " + snap.level + " 階";
    el("hero-n").className = "hero-n " + cls(snap.overall_status);
    el("hero-title").textContent = (snap.verdict && snap.verdict.headline) || "";
    var ew = snap.early_warning;
    // 「沒有任何升級條件成立」在預警亮著的時候會被讀成「沒事」——這正是
    // 9/25 到 10/12 那段的問題：水位沒過線，速度與背離已經全亮。
    el("hero-sub").textContent = fired.length
      ? "有 " + fired.length + " 條升級條件成立"
      : (ew && ew.active ? "沒有升級條件成立，但預警已亮 " + ew.count + "／" + ew.total
        : "沒有任何升級條件成立");
    var paras = (snap.verdict && snap.verdict.paragraphs) || [];
    el("hero-paras").innerHTML = paras.map(function (p) {
      return "<p>" + esc(p) + "</p>";
    }).join("");
  }

  // 升級階梯量表：五格，走到哪格亮到哪格。入門者不需要知道每階的定義，
  // 只需要知道「現在 1，危機是 4」。
  var LADDER_SHORT = { 1: "重定價", 2: "信用", 3: "去槓桿", 4: "資金", 5: "主權" };
  function renderLadderMeter(snap) {
    var cur = snap.level || 1;
    el("ladder-meter").innerHTML =
      '<div class="anno" style="margin-bottom:7px">危機升級階梯 · 第 ' + cur + " / 5 階</div>"
      + '<div class="lmeter">' + (snap.ladder || []).map(function (r) {
        var state = r.level === cur ? " here " + cls(snap.overall_status)
          : (r.level < cur ? " past" : "");
        return '<div class="lstep' + state + '" title="' + esc(r.title)
          + (r.readout ? " · " + esc(r.readout) : "") + '">'
          + "<i></i><em>" + esc(LADDER_SHORT[r.level] || r.title) + "</em></div>";
      }).join("") + "</div>";
  }

  // 預警：水位越過門檻之前，速度與背離會先亮。門檻與現值都在 Python 那邊
  // 從規則本身算好，這裡只畫。成績連同誤報一起列——沒有誤報紀錄的預警，
  // 讀的人無從判斷它值多少。
  function shortDate(d) {
    return d ? parseInt(d.slice(5, 7), 10) + "/" + parseInt(d.slice(8, 10), 10) : "";
  }
  function termsText(terms) {
    if (!terms) return "規則無法拆解";
    return terms.terms.map(function (t) {
      return t.label + " " + t.current_text + "（" + t.rule_text + "）";
    }).join(terms.mode === "all" ? " 且 " : " 或 ");
  }
  function renderEarlyWarning(snap) {
    var ew = snap.early_warning;
    if (!ew) { el("early-warning").innerHTML = ""; return; }
    var cells = ew.signals.map(function (s) {
      var cls = s.state === true ? " on" : (s.state === null ? " unk" : "");
      var tip = s.code + "：" + s.desc + " · " + termsText(s.terms)
        + (s.since ? " · 自 " + s.since + " 起" : "");
      return '<div class="ewc' + cls + '" title="' + esc(tip) + '"><i></i><em>'
        + esc(s.code) + "</em></div>";
    }).join("");
    var head = ew.active
      ? '<b class="t-watch">預警 ' + ew.count + "／" + ew.total + "</b> · 自 "
        + esc(shortDate(ew.since)) + " 起（第 " + ew.days + " 個交易日）"
      : "預警 " + (ew.count == null ? "—" : ew.count) + "／" + ew.total + " · 未啟動";
    var r = ew.record, sm = r.summary;
    var early = sm.hit + sm.miss + sm.pending;
    var how = "回測自 " + r.from + "：亮起時" + r.calm_label + "才算預警，之後 " + r.window
      + " 個交易日內" + r.outcome_label + "算成功。另有 " + sm.concurrent
      + " 次亮起時股市已經在跌，只算確認。";
    el("early-warning").innerHTML =
      '<div class="anno" style="margin-bottom:6px">' + head + "</div>"
      + '<div class="ewrow">' + cells + "</div>"
      + '<div class="ewrec" title="' + esc(how) + '">過去紀錄：股市還在高點時亮起 ' + early
      + " 次 <span>→ 成功 " + sm.hit + " · 誤報 " + sm.miss + " · 觀察中 " + sm.pending
      + "</span></div>";
  }

  // 距下一階：每一階攤成一條線，左端是平常的樣子（近兩年中位數，或同一種
  // 變動的典型幅度），右端紅線是觸發。門檻與位置都在 Python 那邊從規則本身
  // 算好，這裡只畫、不寫任何數字——兩邊各存一份門檻，遲早會對不上。
  function proximityRail(p) {
    if (!p || p.position == null) {
      return '<span class="nrail dead"></span>';
    }
    var pos = Math.max(0, Math.min(100, p.position * 100));
    return '<span class="nrail"><b class="' + (p.position >= 1 ? "t-alarm" : "")
      + '" style="left:' + pos.toFixed(0) + '%"></b></span>';
  }
  function proximityText(p, every) {
    if (!p) return "規則無法換算成刻度";
    if (p.position == null) return "資料不足，無法換算";
    // 「或」只要一條成立就觸發，首屏只放最接近的那條；「且」兩條都要，全列
    var shown = (p.mode === "all" || every) ? p.gauges : p.gauges.slice(0, 1);
    return shown.map(function (g) {
      return g.label + " " + g.current_text + " → " + g.trigger_text;
    }).join(p.mode === "all" ? " 且 " : " 或 ");
  }
  function renderNextRungs(snap) {
    var cur = snap.level || 1;
    // 舊版 latest.json 沒有 proximity 欄位：不畫，而不是畫一排「資料不足」
    var higher = (snap.ladder || []).filter(function (r) {
      return r.level > cur && r.proximity !== undefined;
    });
    el("next-rungs").innerHTML = !higher.length ? "" :
      '<div class="anno" style="margin-bottom:4px">離下一階還有多遠 · 左端＝平常　紅線＝觸發</div>'
      + higher.map(function (r) {
        return '<div class="nrow" title="' + esc(r.title + " · " + proximityText(r.proximity, true)) + '">'
          + '<span class="nl">第 ' + r.level + " 階 " + esc(LADDER_SHORT[r.level] || r.title) + "</span>"
          + proximityRail(r.proximity)
          + '<span class="nv">' + esc(proximityText(r.proximity)) + "</span></div>";
      }).join("");
  }

  // 整盤亮燈：同一個階也有輕重。8 月初和 10 月都是第 1 階，亮燈數卻從 6
  // 變成 10。兩排用同一套門檻量，差異只來自資料，不來自改過的尺。
  function breadthRow(label, c, extra) {
    var squares = ["alarm", "press", "watch", "ok"].map(function (s) {
      return new Array((c[s] || 0) + 1).join('<i class="' + s + '"></i>');
    }).join("");
    return '<div class="brow' + (extra ? " " + extra : "") + '" title="警報 ' + c.alarm
      + " · 明確壓力 " + c.press + " · 警示 " + c.watch + " · 正常 " + c.ok + '">'
      + '<span class="bl">' + esc(label) + "</span>"
      + '<span class="bsq">' + squares + "</span>"
      + '<span class="bn"><b>' + c.lit + "</b>／" + c.rated + "</span></div>";
  }
  function renderBreadth(snap) {
    var b = snap.breadth;
    if (!b || !b.now) { el("breadth").innerHTML = ""; return; }
    var trend = "";
    if (b.then) {
      var d = b.now.lit - b.then.lit;
      trend = d > 0 ? "比 " + b.days + " 天前多 " + d + " 個"
        : (d < 0 ? "比 " + b.days + " 天前少 " + (-d) + " 個" : "和 " + b.days + " 天前一樣");
    }
    el("breadth").innerHTML =
      '<div class="anno" style="margin-bottom:4px">整盤亮燈 · 警示以上的指標' + (trend ? " · " + trend : "") + "</div>"
      + breadthRow("今天", b.now)
      + (b.then ? breadthRow(b.then_date.slice(5).replace("-", "/"), b.then, "then") : "");
  }

  // 壓力分布：取代首屏的四段文字。點在右邊＝這指標在自己近兩年區間的
  // 高檔。「利率在頂、信用在底」這個結論直接用位置講，不用句子。
  var PMAP = [
    ["y30", "長天期公債利率", "30Y"],
    ["hy_oas", "企業借錢成本", "HY OAS"],
    ["ccc_oas", "最弱企業借錢成本", "CCC OAS"],
    ["vix", "股市恐慌指數", "VIX"],
    ["move", "債市恐慌指數", "MOVE"],
    ["usdjpy", "日圓匯率", "USD/JPY"],
    ["sofr_iorb", "銀行資金鬆緊", "SOFR−IORB"],
  ];
  function renderPressureMap(snap) {
    var byKey = {};
    (snap.indicators || []).forEach(function (i) { byKey[i.key] = i; });
    var rows = PMAP.map(function (p) {
      var i = byKey[p[0]];
      if (!i || i.pct_rank == null) return "";
      var pct = Math.max(0, Math.min(100, i.pct_rank));
      // 列本身是 span：<summary> 只能放片語內容，grid 版面交給 CSS
      var row = '<span class="prow" title="' + esc(i.label) + " " + esc(i.display)
        + (i.range_text ? " · " + esc(i.range_text) : "") + '">'
        + '<span class="pl">' + esc(p[1]) + "<i>" + esc(p[2]) + "</i></span>"
        + '<span class="prail"><i class="pmid"></i><b class="' + cls(i.status)
        + '" style="left:' + pct.toFixed(0) + '%"></b></span>'
        + '<span class="ppct">' + pct.toFixed(0) + "</span></span>";
      var body = explainList(i);
      return body
        ? '<details class="pex"><summary>' + row + "</summary>" + body + "</details>"
        : '<div class="pex">' + row + "</div>";
    }).join("");
    el("pressure-map").innerHTML =
      '<div class="paxis"><span>← 兩年最低</span><span>兩年最高 →</span></div>' + rows;
  }

  function renderTiers(snap) {
    var keys = Object.keys(snap.tiers || {}).sort(function (a, b) { return a - b; });
    el("tiers").innerHTML = keys.map(function (k) {
      var t = snap.tiers[k];
      return '<div class="tier">'
        + '<div class="anno">TIER ' + esc(k) + " &nbsp;" + esc(t.short) + "</div>"
        + '<div class="st ' + cls(t.status) + '">' + sevMark(t.severity, t.status)
        + "<b>" + esc(t.label) + "</b></div>"
        + '<div class="rd">' + esc(t.readout) + "</div>"
        + '<div class="plain">' + esc(t.plain || "") + "</div>"
        + "</div>";
    }).join("");
  }

  function renderAlerts(snap) {
    var wires = (snap.tripwires || []).slice().sort(function (a, b) {
      var rank = function (w) { return w.state === true ? 0 : (w.state === null ? 1 : 2); };
      return rank(a) - rank(b);
    });
    el("alerts").innerHTML = wires.map(function (w) {
      var fired = w.state === true;
      var unknown = w.state === null;
      var badge = fired ? "已觸發" : (unknown ? "資料不足" : "未觸發");
      var tone = fired ? "t-alarm" : (unknown ? "t-unknown" : "t-ok");
      return '<div class="alert' + (fired ? " fired" : "") + '">'
        + '<span class="badge ' + tone + '">' + badge + "</span>"
        + "<div><code>" + esc(w.code) + "</code>"
        + '<div class="anno">' + esc(w.group) + "</div>"
        + "<p>" + esc(w.desc) + "</p></div></div>";
    }).join("");
  }

  // 火花線：單一序列，所以不需要圖例——標題就是序列名。近 20 個觀測用
  // 狀態色強調，其餘用弱化灰，避免整條線都在喊。
  function sparkline(host, series, status) {
    if (!series || !series.values || series.values.length < 2) {
      host.innerHTML = '<div class="anno" style="padding:12px 0">歷史資料累積中</div>';
      return;
    }
    var values = series.values, dates = series.dates;
    var n = values.length, W = 300, H = 44, PAD = 3;
    var lo = Math.min.apply(null, values), hi = Math.max.apply(null, values);
    var span = (hi - lo) || Math.abs(hi) || 1;
    var x = function (i) { return (i / (n - 1)) * W; };
    var y = function (v) { return H - PAD - ((v - lo) / span) * (H - PAD * 2); };
    var path = function (from) {
      var d = "";
      for (var i = from; i < n; i++) d += (i === from ? "M" : "L") + x(i).toFixed(1) + " " + y(values[i]).toFixed(1);
      return d;
    };
    var recentFrom = Math.max(0, n - 20);
    var zeroLine = (lo < 0 && hi > 0)
      ? '<line class="axis" x1="0" y1="' + y(0).toFixed(1) + '" x2="' + W + '" y2="' + y(0).toFixed(1) + '"/>'
      : "";

    host.innerHTML =
      '<svg viewBox="0 0 ' + W + " " + H + '" preserveAspectRatio="none" role="img" '
      + 'aria-label="近 ' + n + ' 個觀測的走勢">'
      + zeroLine
      + '<path class="line" d="' + path(0) + '"/>'
      + '<path class="recent ' + cls(status) + '" style="stroke:currentColor" d="' + path(recentFrom) + '"/>'
      + '<circle class="head ' + cls(status) + '" style="fill:currentColor" cx="' + x(n - 1).toFixed(1)
      + '" cy="' + y(values[n - 1]).toFixed(1) + '" r="3"/>'
      + '<line class="cross" x1="0" y1="0" x2="0" y2="' + H + '"/>'
      + '<circle class="cursor" r="3.5" cx="0" cy="0" style="fill:var(--ink)"/>'
      + '<rect class="hit" x="0" y="0" width="' + W + '" height="' + H + '"/>'
      + "</svg>"
      + '<div class="tip"></div>';

    var svg = host.querySelector("svg");
    var cross = host.querySelector(".cross");
    var cursor = host.querySelector(".cursor");
    var tip = host.querySelector(".tip");

    function move(event) {
      var box = svg.getBoundingClientRect();
      var px = ((event.touches ? event.touches[0].clientX : event.clientX) - box.left) / box.width;
      var i = Math.max(0, Math.min(n - 1, Math.round(px * (n - 1))));
      cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i));
      cursor.setAttribute("cx", x(i)); cursor.setAttribute("cy", y(values[i]));
      cross.style.visibility = cursor.style.visibility = "visible";
      tip.textContent = dates[i] + "  " + values[i];
      tip.style.left = (x(i) / W * 100) + "%";
      tip.style.top = "-2px";
      tip.style.opacity = "1";
    }
    function leave() {
      cross.style.visibility = cursor.style.visibility = "hidden";
      tip.style.opacity = "0";
    }
    svg.addEventListener("mousemove", move);
    svg.addEventListener("touchmove", move, { passive: true });
    svg.addEventListener("mouseleave", leave);
    svg.addEventListener("touchend", leave);
  }

  function trackHtml(indicator) {
    var t = indicator.track;
    if (!t || !t.segments || !t.segments.length) return "";
    var segs = t.segments.map(function (s) {
      return '<div class="seg bg-' + (STATUS_CLASS[s.status] || "unknown")
        + '" style="width:' + s.width_pct.toFixed(2) + '%" title="' + esc(s.label) + '"></div>';
    }).join("");
    var first = t.segments[0], last = t.segments[t.segments.length - 1];
    return '<div class="track"><div class="bar">' + segs
      + '<div class="mk" style="left:calc(' + t.marker_pct.toFixed(2) + '% - 1px)"></div></div>'
      + '<div class="lab"><span>' + esc(first.label) + "</span><span>"
      + esc(last.label) + "</span></div></div>";
  }

  function renderTiles(snap, series) {
    var byKey = {};
    (snap.indicators || []).forEach(function (i) { byKey[i.key] = i; });
    var host = el("tiles");
    host.innerHTML = TILE_KEYS.map(function (key) {
      var i = byKey[key];
      if (!i) return "";
      var delta = i.change_display ? '<span class="delta">' + esc(i.change_display) + " 單日</span>" : "";
      var dist = i.distance_text
        ? '<div class="dist ' + cls(i.status) + '">' + esc(i.distance_text) + "</div>" : "";
      // 門檻在 Python 那邊按 freq 算好（日／週／月各不同），這裡只讀結果——
      // 月頻的指標用日頻的尺去量，會每天都喊過期。
      var stale = i.stale
        ? ' <span class="t-press" style="font-weight:700">· 已 ' + i.stale_days + ' 天未更新</span>'
        : "";
      var explain = explainList(i);
      return '<div class="tile">'
        + '<div class="cap"><span class="name">' + esc(i.label) + "</span>"
        + '<span class="' + cls(i.status) + '">' + sevMark(i.severity, i.status)
        + ' <span style="font-family:var(--mono);font-size:11px;font-weight:700;letter-spacing:.08em">'
        + esc(i.status_label) + "</span></span></div>"
        + '<div class="val">' + esc(i.display) + delta + "</div>"
        + dist
        + trackHtml(i)
        + '<div class="spark" data-key="' + esc(key) + '"></div>'
        + (explain ? '<details class="xpl"><summary>這是什麼？怎麼讀？</summary>'
                     + explain + "</details>" : "")
        + '<div class="anno" style="margin-top:8px">資料日 ' + esc(i.date || "—")
        + " · " + esc(i.source_label || "") + stale + "</div>"
        + "</div>";
    }).join("");

    host.querySelectorAll(".spark").forEach(function (node) {
      var key = node.dataset.key;
      sparkline(node, series[key], (byKey[key] || {}).status);
    });
  }

  function renderLadder(snap) {
    el("ladder").innerHTML = (snap.ladder || []).map(function (r) {
      return '<div class="rung' + (r.here ? " here" : "") + '">'
        + '<div class="n">' + r.level + "</div>"
        + "<div><h3>" + esc(r.title) + '</h3><div class="sig">' + esc(r.signal) + "</div></div>"
        + '<div class="rd ' + (r.here ? "t-press" : "t-ok") + '">'
        + (r.here ? "◀ 現在在這裡" : esc(r.readout || "未到"))
        + (r.level > (snap.level || 1) && r.proximity !== undefined
          ? '<div class="rprox" title="' + esc(proximityText(r.proximity, true)) + '">'
            + proximityRail(r.proximity) + "</div>" : "")
        + "</div></div>";
    }).join("");
  }

  // 歷史先例：預設收合，但摘要行直接寫出「日圓在第幾幕」——那是整段的
  // 重點，不該藏在展開後面。
  function precedentsHtml(chain) {
    var cases = chain.precedents || [];
    if (!cases.length) return "";
    var acts = cases.map(function (c) {
      return esc((c.name || "").split("·")[0].trim()) + " " + esc(c.yen_act || "");
    }).join(" ／ ");

    var body = cases.map(function (c) {
      var steps = (c.steps || []).map(function (st) {
        return '<div class="pstep k-' + esc(st.kind || "") + '">'
          + '<span class="pw">' + esc(st.week || "") + "</span>"
          + '<span class="pl">' + esc(st.label || "") + "</span></div>";
      }).join("");
      return '<div class="pcase"><h4>' + esc(c.name || "") + "</h4>"
        + '<div class="pact">日圓在 ' + esc(c.yen_act || "") + "</div>"
        + '<div class="pmeta">' + esc(c.shape || "") + " · " + esc(c.length || "")
        + " · " + esc(c.outcome || "") + "</div>"
        + '<div class="psteps">' + steps + "</div>"
        + '<p class="plesson">' + esc(c.lesson || "") + "</p></div>";
    }).join("");

    return '<details class="prec"><summary>歷史上走完的樣子：' + acts + "</summary>"
      + body + "</details>";
  }

  function renderChains(snap) {
    el("chains").innerHTML = (snap.chains || []).map(function (c) {
      var pips = (c.nodes || []).map(function (nd) {
        return '<span class="' + (nd.state === "live" ? "on" : "") + '" title="' + esc(nd.label) + '"></span>';
      }).join("");
      var next = (c.nodes || []).filter(function (nd) { return nd.state !== "live"; })[0];
      return '<div class="chain"><div class="hd">'
        + "<h3>" + esc(c.title) + "</h3>"
        + '<span class="cnt">' + c.live + " / " + c.total + " 節點</span></div>"
        + '<div class="pips">' + pips + "</div>"
        + '<div class="nx">' + (next
          ? "下一步：<b>" + esc(next.label) + "</b><br>" + esc(next.cond)
          : "整條鏈已全部觸發。") + "</div>"
        + precedentsHtml(c) + "</div>";
    }).join("");
  }

  function render(snap, series) {
    renderHeader(snap);
    renderEarlyWarning(snap);
    renderLadderMeter(snap);
    renderNextRungs(snap);
    renderBreadth(snap);
    renderPressureMap(snap);
    renderTiers(snap);
    renderAlerts(snap);
    renderTiles(snap, series || {});
    renderLadder(snap);
    renderChains(snap);
    document.title = "第 " + snap.level + " 階 · 流動性與尾部風險監測";
  }

  function bootstrap(id) {
    var node = document.getElementById(id);
    try { return JSON.parse(node.textContent); } catch (e) { return null; }
  }

  var fallbackSnap = bootstrap("boot-snapshot");
  var fallbackSeries = bootstrap("boot-series") || {};
  render(fallbackSnap, fallbackSeries);
  // 畫面上是哪一次掃描。重抓到同一次就不重畫——重畫會把讀者點開的說明
  // 全部收回去，而且數字本來就一樣。
  var shown = fallbackSnap && fallbackSnap.scan_time;

  // 動態載入：HTML 可能被瀏覽器或 CDN 快取，但 JSON 每次都帶時間戳重抓，
  // 所以開著的分頁在下一次掃描後重新整理就會看到新數字。
  function refresh() {
    var bust = "?t=" + Date.now();
    Promise.all([
      fetch("latest.json" + bust, { cache: "no-store" }).then(function (r) { return r.json(); }),
      fetch("series.json" + bust, { cache: "no-store" }).then(function (r) { return r.json(); })
        .catch(function () { return fallbackSeries; }),
    ]).then(function (out) {
      if (out[0] && out[0].scan_time) {
        if (out[0].scan_time !== shown) {
          render(out[0], out[1] || {});
          shown = out[0].scan_time;
        }
        el("live-note").textContent = "已載入最新掃描";
      }
    }).catch(function () {
      // 用 file:// 開啟或離線時 fetch 會失敗，此時內嵌的那份已經畫好了。
      el("live-note").textContent = "使用頁面內嵌的快照";
    });
  }
  refresh();
  setInterval(refresh, 15 * 60 * 1000);
})();
"""

def _adsense_head(site):
    """AdSense 的載入程式碼。沒設定 client 就回傳空字串——不是隱藏廣告，
    是根本不把第三方 script 放進頁面，訪客不會被追蹤。"""
    client = ((site or {}).get("adsense") or {}).get("client", "").strip()
    if not client:
        return ""
    return ('<script async src="https://pagead2.googlesyndication.com/pagead/js/'
            'adsbygoogle.js?client=%s" crossorigin="anonymous"></script>\n'
            % _esc(client))


def _ad_unit(site, position):
    """單一廣告位。client 或該位置的 slot 沒填就不輸出。"""
    adsense = (site or {}).get("adsense") or {}
    client = adsense.get("client", "").strip()
    slot = (adsense.get("slots") or {}).get(position, "").strip()
    if not client or not slot:
        return ""
    return (
        '<div class="adbox"><span class="anno">贊助內容</span>\n'
        '  <ins class="adsbygoogle" style="display:block" '
        'data-ad-client="%s" data-ad-slot="%s" '
        'data-ad-format="auto" data-full-width-responsive="true"></ins>\n'
        '  <script>(adsbygoogle = window.adsbygoogle || []).push({});</script>\n'
        '</div>' % (_esc(client), _esc(slot)))


def render_privacy_html(site, repo_url=""):
    """隱私權政策。AdSense 審核會檢查這頁，而且投放個人化廣告本來就需要它。"""
    adsense_on = bool(((site or {}).get("adsense") or {}).get("client", "").strip())
    email = (site or {}).get("contact_email", "").strip()
    cookie_section = (
        "<h2>廣告與 Cookie</h2>"
        "<p>本站使用 Google AdSense 投放廣告。Google 及其合作夥伴會使用 Cookie，"
        "依據您先前造訪本站或其他網站的紀錄來投放廣告。</p>"
        "<p>您可以前往 <a href=\"https://www.google.com/settings/ads\">廣告設定</a> "
        "停用個人化廣告，或前往 <a href=\"https://www.aboutads.info/choices/\">"
        "aboutads.info</a> 停用第三方供應商的 Cookie。</p>"
        "<p>歐洲經濟區、英國與瑞士的訪客，會在首次造訪時看到同意聲明；"
        "您的選擇會被記住，可隨時透過頁尾的連結修改。</p>"
    ) if adsense_on else (
        "<h2>廣告與 Cookie</h2>"
        "<p>本站目前<strong>沒有</strong>投放廣告，也沒有載入任何廣告或分析用的第三方程式碼。</p>"
    )
    contact = ("<p>聯絡方式：<a href=\"mailto:%s\">%s</a></p>" % (_esc(email), _esc(email))
               ) if email else ""

    return """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#0B0E13">
<title>隱私權政策 — 流動性與尾部風險監測</title>
<style>%s
.wrap{max-width:720px}
h2{font-family:var(--mono);font-size:14px;letter-spacing:.02em;margin:32px 0 10px}
p,li{font-size:14.5px;color:var(--ink-soft);line-height:1.7}
</style>
</head>
<body>
<div class="wrap">
<header><div class="masthead"><div>
  <div class="anno">隱私權政策 / PRIVACY POLICY</div>
  <h1>流動性與尾部風險監測</h1>
</div></div></header>

<section>
<h2>本站蒐集什麼</h2>
<p>本站是一個靜態網頁，<strong>不要求註冊、不蒐集姓名或電子郵件、沒有登入功能</strong>。
所有顯示的數據都來自公開資料源，與訪客無關。</p>

<h2>伺服器記錄</h2>
<p>本站託管於 GitHub Pages。GitHub 基於維運與資安需求，可能記錄訪客的 IP 位址與瀏覽器資訊，
這部分適用 <a href="https://docs.github.com/site-policy/privacy-policies/github-privacy-statement">GitHub 的隱私權聲明</a>，本站無法存取這些記錄。</p>

%s

<h2>外部連結</h2>
<p>本站包含指向 FRED、紐約聯準銀行等外部網站的連結。點擊後即適用該網站自己的隱私權政策。</p>

<h2>免責聲明</h2>
<p>本站為個人監測用的指標與傳導路徑整理，數值取自公開資料源並可能有時間落差或修正，
<strong>不構成投資建議</strong>。</p>

%s
<p style="margin-top:28px"><a href="./">← 回到主頁</a>%s</p>
</section>
</div>
</body>
</html>
""" % (_CSS, cookie_section, contact,
       (' · <a href="%s">原始碼</a>' % _esc(repo_url)) if repo_url else "")


def render_public_html(snapshot, series_payload, changes, repo_url="", site=None):
    boot_snapshot = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":"))
    boot_series = json.dumps(series_payload, ensure_ascii=False, separators=(",", ":"))
    script = _JS.replace("__TILE_KEYS__", json.dumps(TILE_KEYS))

    change_rows = "".join(
        '<div class="alert"><span class="badge %s">%s</span><div><p>%s</p></div></div>'
        % ({"alert": "t-alarm", "warn": "t-watch"}.get(sev, "t-info"),
           {"alert": "變化", "warn": "留意", "info": "記錄"}.get(sev, "記錄"), _esc(text))
        for sev, text in changes[:8])

    console_link = "console.html"
    repo_line = ('<a href="%s">原始碼與完整歷史</a> · ' % _esc(repo_url)) if repo_url else ""
    # 數格數，不要寫死。加一個指標就得記得回來改文案的地方，遲早會忘。
    gauge_count = sum(1 for i in snapshot.get("indicators", []) if not i.get("hidden"))

    return """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#0B0E13">
<title>流動性與尾部風險監測</title>
<meta name="description" content="美國流動性與尾部風險的五層監測盤，每個交易日收盤後自動更新。先講結論，再給數字。">
<meta property="og:title" content="流動性與尾部風險監測">
<meta property="og:description" content="五層壓力盤 · 每日自動掃描 · 資料取自 FRED／NY Fed／市場報價">
%s<style>%s</style>
</head>
<body>
<div class="wrap">

<header>
  <div class="masthead">
    <div>
      <div class="anno">系統壓力盤 / SYSTEMIC PRESSURE CONSOLE</div>
      <h1>流動性與尾部風險監測</h1>
    </div>
    <div class="stamp anno">
      <div class="live"><span class="dot"></span>每日自動掃描</div>
      <div>資料截至 <span id="as-of" class="num">—</span></div>
      <div>掃描時間 <span id="scanned" class="num">—</span></div>
      <div id="live-note">載入中…</div>
      <a class="tofull" href="%s"><b>完整版控制盤 →</b><span>全部 %d 格指標 · 傳導鏈細節</span></a>
    </div>
  </div>
</header>

<div class="verdict">
  <div class="verdict-grid">
    <div>
      <div class="hero" id="hero-sub">載入中…</div>
      <span class="hero-n" id="hero-n">—</span>
      <div class="hero-title" id="hero-title"></div>
      <div id="early-warning" class="ewbox"></div>
      <div id="ladder-meter"></div>
      <div id="next-rungs" class="lnext"></div>
    </div>
    <div>
      <div id="breadth" class="breadth"></div>
      <div class="anno">壓力集中在哪 · 每個點＝該指標在自己近兩年區間的位置</div>
      <div id="pressure-map"></div>
      <details class="prose"><summary>文字判讀</summary><div id="hero-paras"></div></details>
    </div>
  </div>
</div>

<div class="tiers" id="tiers"></div>

%s

<section>
  <div class="shead"><h2>現在該注意什麼</h2>
    <span class="anno">TRIPWIRES · 任一成立即重新評估</span></div>
  <p class="lede">這幾條是獨立的升級條件，不需要同時成立。任何一條由「未觸發」翻成
    「已觸發」，就代表情勢的<strong>性質</strong>變了，不只是數字動了。</p>
  <div class="alerts" id="alerts"></div>
</section>

<section>
  <div class="shead"><h2>關鍵指標</h2>
    <span class="anno">GAUGES · 六格總覽</span></div>
  <p class="lede">每格是一層的代表。<strong>橫條是閾值帶</strong>——直線是現在的位置，
    顏色由左到右代表越來越嚴重；下方的折線是近半年走勢，滑過去可看每一天的數值。
    嚴重度用方塊格數表示，不只用顏色。</p>
  <div class="tiles" id="tiles"></div>
</section>

<section>
  <div class="shead"><h2>現在在第幾階</h2>
    <span class="anno">ESCALATION</span></div>
  <p class="lede">「危機」有幾個明確標誌：資金斷裂、信用擴張、被迫去槓桿、相關性衝到 1。
    階梯取最高成立者——越往下，代表市場的運作本身出了問題，而不只是價格在動。</p>
  <div class="ladder" id="ladder"></div>
</section>

<section>
  <div class="shead"><h2>壓力沿著哪條路走</h2>
    <span class="anno">TRANSMISSION · 傳導鏈</span></div>
  <p class="lede">每條鏈是一條實際的傳導路徑。價值不在預測哪根引信會被點燃，
    而在看出壓力已經走到第幾步，以及<strong>下一步需要什麼條件</strong>。</p>
  <div class="chains" id="chains"></div>
</section>

<section>
  <div class="shead"><h2>與上次掃描相比</h2>
    <span class="anno">DELTA</span></div>
  <p class="lede">自動掃描的重點不在重印水位，而在標出<strong>移動</strong>。</p>
  <div class="alerts">%s</div>
</section>

<section>
  <div class="shead"><h2>怎麼讀這張表</h2><span class="anno">HOW TO READ</span></div>
  <div class="explain">
    <div>
      <h3>資金流動性 ≠ 市場流動性</h3>
      <p>Tier 1 是「水管」，慢變數，數日到數週才動一次，但它一旦出事就是真正的危機。
        Tier 3／4 是市場流動性，可以在數小時內蒸發。</p>
      <p>所以水管型指標是<strong>落後</strong>指標——它亮燈時事情已經很大了；
        而波動率亮燈不代表系統有事。</p>
    </div>
    <div>
      <h3>層級是管道，不是嚴重度</h3>
      <p>Tier 1 到 5 標示的是壓力走哪條管道、以什麼速度傳導，不是嚴重度排名。
        2024 年 8 月的日圓套利平倉是純 Tier 3／4 事件，日經單日崩 12%%，
        但從未碰到 Tier 1。</p>
    </div>
    <div>
      <h3>看速度，不看水位</h3>
      <p>USD/JPY 到 163 本身不是警報，單日反轉 −2%% 才是。30Y 同理：
        關鍵是單日 +10bps 與之後黏不黏得住，而不是它站在哪個整數關卡。</p>
      <p>閾值需要隨 regime 校準——寫在降息預期時代的門檻，在升息預期時代會失效。</p>
    </div>
    <div>
      <h3>抓不到資料 ≠ 沒問題</h3>
      <p>任何一條規則只要引用到缺資料的指標，一律標成「資料不足」而不是「未觸發」。
        把抓不到的指標當成安全，是最危險的誤判方向。</p>
    </div>
  </div>
</section>

%s

<footer>
  <div>資料來源：FRED（聖路易聯準銀行）· NY Fed 公開市場操作 · 市場報價。
    每日美股收盤後由 GitHub Actions 自動掃描並重建本頁。</div>
  <div style="margin-top:8px">%s<a href="%s">完整版控制盤（含全部 %d 格指標與傳導鏈細節）</a>
    · <a href="latest.json">原始 JSON</a>
    · <a href="privacy.html">隱私權政策</a></div>
  <p class="disc">本頁為個人監測用的指標與傳導路徑整理，數值取自公開資料源並可能有時間落差或修正，
    <strong>不構成投資建議</strong>。判定為「重定價」不代表不會升級，
    只代表升級所需的條件目前尚未成立。</p>
</footer>

</div>

<script id="boot-snapshot" type="application/json">%s</script>
<script id="boot-series" type="application/json">%s</script>
<script>%s</script>
</body>
</html>
""" % (_adsense_head(site), _CSS,
       console_link, gauge_count,
       _ad_unit(site, "after_hero"),
       change_rows, _ad_unit(site, "footer"), repo_line, console_link, gauge_count,
       boot_snapshot.replace("</", "<\\/"), boot_series.replace("</", "<\\/"), script)
