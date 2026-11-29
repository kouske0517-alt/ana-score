"""使い方:
  python -m anascope collect --date 20261129 [--venue 東京] [--race 11 12]
"""
from __future__ import annotations

import argparse

from .collect import collect_day


def main() -> None:
    ap = argparse.ArgumentParser(prog="anascope")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect", help="出馬表・馬柱・オッズを取得して品質チェック")
    c.add_argument("--date", required=True, help="YYYYMMDD")
    c.add_argument("--venue", nargs="*")
    c.add_argument("--race", nargs="*", type=int)
    ev = sub.add_parser("evaluate", help="手順1〜8で1レースを評価してレポートを出す")
    ev.add_argument("race_id")
    ev.add_argument("--no-trends", action="store_true")
    bt = sub.add_parser("backtest", help="終了済みレースで検証")
    bt.add_argument("--dates", nargs="*", default=[])
    bt.add_argument("--race", nargs="*", type=int, default=[11])
    bt.add_argument("--no-trends", action="store_true")
    bt.add_argument("--report", action="store_true")
    st = sub.add_parser("settle", help="評価済みレースの結果を取り込み、記録と回収率を更新")
    st.add_argument("--date", required=True, help="YYYY-MM-DD")
    sub.add_parser("site", help="スマホ用の画面（静的HTML）を site/ に書き出す")
    a = ap.parse_args()

    if a.cmd == "site":
        from .site import build
        out = build()
        print(f"書き出し: {out / 'index.html'}")
        return

    if a.cmd == "settle":
        import glob, json
        from . import records
        from .config import DATA_DIR
        from .sources import netkeiba_fetch as nf, netkeiba_parse as npz
        latest = {}
        for f in sorted(glob.glob(str(DATA_DIR / "evaluations" / a.date / "*.json"))):
            latest[f.split("/")[-1].split("_")[0]] = f      # レースごとに最後の評価（発走前の最終判断）を採用
        for rid, f in latest.items():
            ev = json.load(open(f, encoding="utf-8"))
            res = npz.parse_result(nf.fetch_result(rid))
            if not res.get("available"):
                print(f"{rid}: 結果ページ未公開（後で再実行）")
                continue
            rec = records.settle(ev, res)
            records.append(rec)
            print(f"{rec['race']}: {rec['verdict']} 本命{rec['honmei']}→{rec['honmei_finish']}着 "
                  f"勝ち馬{rec['winner']}({rec['winner_popularity']}人気) 賭け{rec['stake']}円 払戻{rec['payout']}円")
        print(json.dumps(records.summary(records.load()), ensure_ascii=False))
        return

    if a.cmd == "backtest":
        from . import backtest
        if a.dates:
            backtest.run(a.dates, a.race, with_trends=not a.no_trends, log=lambda m: print(m, flush=True))
        print(backtest.report())
        return

    if a.cmd == "evaluate":
        from .pipeline import evaluate_race
        from .report import render
        res = evaluate_race(a.race_id, with_trends=not a.no_trends)
        md = render(res)
        out = res["_path"].replace(".json", ".md")
        open(out, "w", encoding="utf-8").write(md)
        print(md)
        print(f"\n保存: {out}")
        return

    if a.cmd == "collect":
        for item in collect_day(a.date, a.venue, a.race):
            m, s = item["meta"], item["snap"]
            q = s["quality"]
            mark = "OK " if q["ok"] else "見送り"
            print(f"[{mark}] {m['venue']}{m['race_no']}R {s['card']['name']} {m['surface']}{m['distance']}m "
                  f"{m['post_time']}  {s['odds_label']}")
            for b in q["blockers"]:
                print(f"     ✕ {b}")
            for w in q["warnings"][:5]:
                print(f"     △ {w}")


if __name__ == "__main__":
    main()
