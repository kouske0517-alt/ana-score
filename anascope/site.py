"""段階5：スマホで見る Web 画面（静的HTML）。

data/evaluations/*/*.json と data/records/*.jsonl から site/ に HTML を書き出す。
  site/index.html            … 成績まとめ ＋ 日付ごとのレース一覧（各レースの最新評価）
  site/race/<評価ファイル名>.html … 1レースの詳細（結論 → 印 → 根拠 → 不安点 → 買いライン → 買い方）
JavaScript もネット上の部品も使わないので、GitHub Pages でもファイルを直接開いても同じに見える。
"""
from __future__ import annotations

import json
import shutil
from html import escape
from pathlib import Path

from . import records
from .bets import LABEL
from .config import DATA_DIR, ROOT
from .post import posts, x_weight
from .report import _horse_lines, _pct, focus_horses, race_worries

SITE_DIR = ROOT / "site"
VERDICT_CLASS = {"勝負": "go", "推奨": "rec", "見送り": "skip"}

CSS = """
:root{--bg:#f6f5f1;--card:#fff;--ink:#1d1d1b;--sub:#6b6a65;--line:#e3e1da;--accent:#0b6e4f;
--go:#c0392b;--rec:#0b6e4f;--skip:#8a8984;--warn:#b7791f;--bar:#d9e8e1}
@media (prefers-color-scheme:dark){:root{--bg:#141413;--card:#1f1f1d;--ink:#ecebe6;--sub:#a3a29c;
--line:#33322f;--accent:#4fbf93;--go:#ef6b5b;--rec:#4fbf93;--skip:#8a8984;--warn:#e0a84a;--bar:#2b3f37}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 -apple-system,BlinkMacSystemFont,
"Hiragino Sans","Noto Sans JP",sans-serif;-webkit-text-size-adjust:100%}
main{max-width:720px;margin:0 auto;padding:12px 16px 48px}
header.top{position:sticky;top:0;z-index:2;background:var(--bg);border-bottom:1px solid var(--line);
padding:10px 16px}
header.top a{color:var(--ink);text-decoration:none;font-weight:700;letter-spacing:.04em}
h1{font-size:19px;line-height:1.4;margin:12px 0 4px}
h2{font-size:15px;margin:22px 0 8px;color:var(--sub);letter-spacing:.05em}
.meta{color:var(--sub);font-size:13px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin:8px 0}
a.card{display:block;color:inherit;text-decoration:none}
.row{display:flex;align-items:center;gap:10px}
.grow{flex:1;min-width:0}
.badge{display:inline-block;border-radius:999px;padding:2px 10px;font-size:13px;font-weight:700;color:#fff;
white-space:nowrap}
.badge.go{background:var(--go)}.badge.rec{background:var(--rec)}.badge.skip{background:var(--skip)}
.big{font-size:22px;font-weight:700}
.num{font-variant-numeric:tabular-nums}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px;text-align:center}
.stat b{display:block;font-size:20px}.stat span{font-size:12px;color:var(--sub)}
.bar{height:8px;background:var(--bar);border-radius:4px;overflow:hidden}
.bar i{display:block;height:100%;background:var(--accent)}
.parts .row{margin:6px 0}.parts .lbl{width:7em;font-size:13px}.parts .v{width:4.5em;text-align:right;font-size:13px}
.mark{display:inline-block;width:1.4em;text-align:center;font-weight:700}
.slot{font-size:12px;color:var(--sub);margin-top:10px}
ul{margin:4px 0;padding-left:1.2em}li{margin:2px 0}
details{background:var(--card);border:1px solid var(--line);border-radius:12px;margin:8px 0}
summary{padding:12px 14px;cursor:pointer;font-weight:700;list-style:none}
summary::-webkit-details-marker{display:none}
summary::after{content:"＋";float:right;color:var(--sub)}details[open] summary::after{content:"－"}
details ul{padding:0 14px 12px 2em}
.warn li{color:var(--warn)}
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch;border:1px solid var(--line);border-radius:12px;
background:var(--card)}
table{border-collapse:collapse;width:100%;font-size:13px;white-space:nowrap}
th,td{padding:7px 8px;border-bottom:1px solid var(--line);text-align:right}
th{color:var(--sub);font-weight:600;background:var(--card);position:sticky;top:0}
td.l,th.l{text-align:left}
tr.buy td{font-weight:700}tr.buy td.ev{color:var(--accent)}
.note{font-size:12px;color:var(--sub);margin:6px 2px}
.hit{color:var(--go);font-weight:700}
.versions a{color:var(--accent)}
textarea{width:100%;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink);
font-family:inherit;font-size:13px;line-height:1.5;padding:8px;resize:vertical}
button.copy{margin-top:6px;border:0;border-radius:999px;padding:8px 16px;background:var(--accent);color:#fff;
font-weight:700;font-size:14px}
"""

COPY_JS = """<script>
document.querySelectorAll('button.copy').forEach(function(b){b.addEventListener('click',function(){
var t=document.getElementById(b.dataset.target),label=b.textContent;
function done(){b.textContent='コピーしました';setTimeout(function(){b.textContent=label},1500)}
if(navigator.clipboard){navigator.clipboard.writeText(t.value).then(done,function(){t.select();document.execCommand('copy');done()})}
else{t.select();document.execCommand('copy');done()}})});
</script>"""


def _post_block(res: dict) -> str:
    p = posts(res)
    rows = int(p["long"].count("\n") * 0.6) + 4
    return ('<h2>発信用</h2><div class="card"><div class="slot" style="margin-top:0">X 向け'
            f'（{x_weight(p["short"])}/280）</div>'
            f'<textarea id="post-short" rows="9" readonly>{escape(p["short"])}</textarea>'
            '<button class="copy" data-target="post-short">コピー</button>'
            '<div class="slot">note・ブログ向け</div>'
            f'<textarea id="post-long" rows="{min(rows, 18)}" readonly>{escape(p["long"])}</textarea>'
            '<button class="copy" data-target="post-long">コピー</button>'
            '<p class="note">人気順位・購入金額は入れていません（仕様）。投稿は自分で行ってください。</p></div>' + COPY_JS)


def _page(title: str, body: str, home: str) -> str:
    return (f'<!doctype html><html lang="ja"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="robots" content="noindex"><title>{escape(title)}</title>'
            f'<style>{CSS}</style></head><body>'
            f'<header class="top"><a href="{home}">ANA SCOPE</a></header><main>{body}</main></body></html>')


def _badge(verdict: str) -> str:
    return f'<span class="badge {VERDICT_CLASS.get(verdict, "skip")}">{escape(verdict)}</span>'


def _yen(x) -> str:
    return f"{x:,}円"


def _roi(x) -> str:
    return "—" if x is None else f"{x * 100:.0f}%"


def _ul(items, cls: str = "") -> str:
    items = list(items)
    if not items:
        return '<p class="meta">なし</p>'
    c = f' class="{cls}"' if cls else ""
    return f"<ul{c}>" + "".join(f"<li>{escape(str(i))}</li>" for i in items) + "</ul>"


def _race_title(c: dict) -> str:
    return f"{c['venue']}{c['race_no']}R {c['name']}"


# ---- レース詳細 ---------------------------------------------------------------

def render_race(res: dict, versions: list[tuple[str, str]] | None = None, home: str = "../index.html") -> str:
    """1レースの詳細ページ。versions は同じレースの評価履歴 [(表示時刻, リンク先)]。"""
    c = res["card"]
    B = [f'<h1>{escape(_race_title(c))}</h1>',
         f'<div class="meta">{c["date"]}　{escape(c["surface"])}{c["distance"]}m　{escape(c["post_time"])}発走</div>']

    a = res.get("ana") or {}
    head = f'<div class="card"><div class="row"><div class="grow">{_badge(res["verdict"])}'
    if res["verdict"] != "見送り" and a.get("stake_yen"):
        head += f'　<span class="meta">目安 {_yen(a["stake_yen"])}</span>'
    head += "</div>"
    if a:
        head += f'<div class="big num">{a["total"]}<span class="meta">/100</span></div>'
    head += "</div>"
    if res["verdict"] == "見送り" and res.get("reasons"):
        head += _ul(res["reasons"])
    head += (f'<div class="note">オッズ：{escape(res["odds_label"])}<br>'
             f'評価時刻：{escape(res["evaluated_at"])}</div></div>')
    B.append(head)

    if not res.get("horses"):
        return _page(_race_title(c), "".join(B) + _post_block(res), home)

    H = {r["umaban"]: r for r in res["horses"]}

    if a.get("parts"):
        mx = {"波乱度": 25, "バイアス合致": 25, "コース適性": 20, "期待値馬": 30}
        rows = "".join(
            f'<div class="row"><span class="lbl">{escape(k)}</span><div class="bar grow">'
            f'<i style="width:{min(100, v / mx.get(k, 100) * 100):.0f}%"></i></div>'
            f'<span class="v num">{v}/{mx.get(k, "")}</span></div>' for k, v in a["parts"].items())
        B.append(f'<h2>穴スコア内訳</h2><div class="card parts">{rows}'
                 f'<div class="note">波乱度の根拠：{escape("・".join(a.get("upset_notes", [])))}</div></div>')

    def line(u, extra=""):
        r = H[u]
        return (f'<div class="row"><span class="mark">{escape(r["mark"] or "")}</span>'
                f'<span class="grow"><b>{u} {escape(r["name"])}</b>{extra}<br><span class="meta num">'
                f'評価{r["grade"]}・AI勝率{_pct(r["win_prob"])}・単勝{r["win_odds"]}倍・期待値{r["ev"]}</span>'
                f'</span></div>')

    def slot(label, units, fmt=line):
        inner = "".join(fmt(u) for u in units) or '<div class="meta">なし</div>'
        return f'<div class="slot">{label}</div>{inner}'

    marks = slot("本命", [res["honmei"]])
    if res.get("taikou"):
        marks += slot("対抗", [res["taikou"]])
    marks += slot("期待値馬", res["ev_horses"]) + slot("穴馬（期待値で狙う）", res["dark_horses"])
    marks += slot("根拠不足（参考扱い・買わない）", res.get("ev_thin", []),
                  lambda u: line(u, f'<br><span class="meta">{escape("・".join(H[u]["thin_reasons"]))}</span>'))
    marks += slot("危険な人気馬", res["danger"], lambda u: line(u, f'　<span class="meta">{H[u]["popularity"]}番人気</span>'))
    B.append(f'<h2>印</h2><div class="card">{marks}</div>')

    focus = focus_horses(res)
    B.append("<h2>根拠</h2>" + "".join(
        f'<details><summary>{escape(H[u]["mark"] or "")}{u} {escape(H[u]["name"])}</summary>'
        + _ul(l.removeprefix("- ") for l in _horse_lines(H[u], res)) + "</details>" for u in focus))

    B.append(f'<h2>不安点</h2><div class="card">{_ul(race_worries(res, focus), "warn")}</div>')

    trs = []
    for r in sorted(res["horses"], key=lambda r: -r["win_prob"]):
        ev = r["ev"]
        buy = (ev or 0) > 1.3 and not r.get("thin")
        bl = "—" if r["buy_line"] == float("inf") else f'{r["buy_line"]}'
        trs.append(f'<tr class="{"buy" if buy else ""}"><td class="l">{escape(r["mark"] or "")}</td>'
                   f'<td>{r["umaban"]}</td><td class="l">{escape(r["name"])}</td><td>{r["grade"]}</td>'
                   f'<td>{_pct(r["win_prob"])}</td><td>{r["win_odds"]}</td>'
                   f'<td class="ev">{ev}{"※" if r.get("thin") else ""}</td><td>{bl}</td></tr>')
    B.append('<h2>買いライン</h2><div class="scroll"><table class="num"><thead><tr><th class="l">印</th><th>馬番</th>'
             '<th class="l">馬名</th><th>評価</th><th>AI勝率</th><th>単勝</th><th>期待値</th><th>買いライン</th>'
             '</tr></thead><tbody>' + "".join(trs) + '</tbody></table></div>'
             '<p class="note">買いライン＝単勝がこの倍率を超えれば期待値1.3超（他馬のオッズが今のままの場合）。'
             '太字＝期待値1.3超。※＝根拠不足で参考値。横にスクロールできます。</p>')

    if res["tickets"]:
        tk = "".join(
            f'<div class="row" style="margin:6px 0"><span class="grow"><b>{LABEL[t["kind"]]}</b> '
            f'{escape(t["text"].split(" ", 1)[1])}<br><span class="meta num">オッズ{t["odds"]}・'
            f'AI的中率{_pct(t["prob"])}・期待値{t["ev"]}</span></span><span class="num">{_yen(t["stake"])}</span></div>'
            for t in res["tickets"])
        total = sum(t["stake"] for t in res["tickets"])
        tk += f'<div class="row" style="border-top:1px solid var(--line);padding-top:8px"><b class="grow">合計</b><b class="num">{_yen(total)}</b></div>'
    else:
        tk = '<div class="meta">買い目なし</div>'
    B.append(f'<h2>買い方</h2><div class="card">{tk}</div>')

    B.append(_post_block(res))
    if versions and len(versions) > 1:
        B.append('<h2>評価履歴</h2><div class="card versions">' + "<br>".join(
            f'<a href="{href}">{escape(t)}</a>' for t, href in versions) + "</div>")
    return _page(_race_title(c), "".join(B), home)


# ---- トップ -------------------------------------------------------------------

def _summary_block(title: str, recs: list[dict]) -> str:
    s = records.summary(recs)
    if not s["races"]:
        return ""
    hit = "—" if s["hit_rate"] is None else f'{s["hit_rate"] * 100:.0f}%'
    by = "　".join(f'{v} {s[v]["races"]}R・回収率{_roi(s[v]["roi"])}' for v in ("勝負", "推奨") if s[v]["races"])
    return (f'<h2>{title}</h2><div class="stats num">'
            f'<div class="stat"><b>{_roi(s["roi"])}</b><span>回収率</span></div>'
            f'<div class="stat"><b>{hit}</b><span>的中率</span></div>'
            f'<div class="stat"><b>{s["bought"]}/{s["races"]}</b><span>購入/評価R</span></div></div>'
            f'<p class="note">賭け {_yen(s["stake"])}・払戻 {_yen(s["payout"])}（推奨額ベース）'
            + (f'<br>{by}' if by else "") + "</p>")


def render_index(races: list[dict], live: list[dict], backtest: list[dict]) -> str:
    """races: [{"res": 評価, "href": 詳細ページ}]（日付の新しい順）。"""
    rec = {r["race_id"]: r for r in live}
    B = [_summary_block("成績（実戦）", live), _summary_block("バックテスト", backtest), "<h2>レース</h2>"]
    if not races:
        B.append('<p class="meta">評価済みのレースはまだありません。</p>')
    day = None
    for item in races:
        res = item["res"]
        c = res["card"]
        if c["date"] != day:
            day = c["date"]
            B.append(f'<div class="slot">{day}</div>')
        a = res.get("ana") or {}
        H = {h["umaban"]: h for h in res.get("horses", [])}
        sub = f'{escape(c["surface"])}{c["distance"]}m・{escape(c["post_time"])}発走'
        if res.get("honmei") in H:
            h = H[res["honmei"]]
            sub += f'<br>◎{h["umaban"]} {escape(h["name"])}'
        r = rec.get(res["race_id"])
        if r:
            pay = f'<span class="hit">払戻 {_yen(r["payout"])}</span>' if r["hit"] else f'払戻 {_yen(r["payout"])}'
            fin = f'本命{r["honmei_finish"]}着・' if r.get("honmei_finish") else ""
            sub += f'<br>結果：{fin}賭け {_yen(r["stake"])}・{pay}'
        score = f'<div class="big num">{a["total"]}</div>' if a else ""
        B.append(f'<a class="card" href="{item["href"]}"><div class="row"><div class="grow">'
                 f'<b>{escape(_race_title(c))}</b>　{_badge(res["verdict"])}<div class="meta">{sub}</div>'
                 f'</div>{score}</div></a>')
    return _page("ANA SCOPE", "".join(B), "index.html")


# ---- 書き出し -----------------------------------------------------------------

def build(out: Path = SITE_DIR, data_dir: Path = DATA_DIR) -> Path:
    if out.exists():
        shutil.rmtree(out)
    (out / "race").mkdir(parents=True)

    by_race: dict[str, list[tuple[Path, dict]]] = {}
    for f in sorted((data_dir / "evaluations").glob("*/*.json")):
        res = json.loads(f.read_text(encoding="utf-8"))
        by_race.setdefault(res["race_id"], []).append((f, res))

    latest = []
    for rid, evs in by_race.items():
        evs.sort(key=lambda x: x[1]["evaluated_at"])
        versions = [(res["evaluated_at"].replace("T", " ")[:16], f"{f.stem}.html") for f, res in evs]
        for f, res in evs:
            (out / "race" / f"{f.stem}.html").write_text(render_race(res, versions), encoding="utf-8")
        f, res = evs[-1]
        latest.append({"res": res, "href": f"race/{f.stem}.html"})
    latest.sort(key=lambda x: (x["res"]["card"]["date"], x["res"]["card"]["post_time"]), reverse=True)

    live = records.load(data_dir / "records" / "records.jsonl")
    bt = records.load(data_dir / "records" / "backtest.jsonl")
    (out / "index.html").write_text(render_index(latest, live, bt), encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    return out
