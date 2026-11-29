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
    st = sub.add_parser("settle", help="評価済みレースの結果を取り込み、記録と回収率を更新（記録済みのレースは飛ばす）")
    st.add_argument("--date", required=True, help="YYYY-MM-DD")
    au = sub.add_parser("auto", help="自動実行：発走前の対象レースを評価（--settle で結果の取り込み）")
    au.add_argument("--settle", action="store_true")
    au.add_argument("--date", help="--settle の対象日 YYYY-MM-DD（省略時は今日）")
    au.add_argument("--dry-run", action="store_true", help="評価せず、対象レースだけ表示")
    ru = sub.add_parser("rules", help="補正ルール（config/custom_rules/）の一覧とチェック。--on/--off で切り替え")
    ru.add_argument("--on", metavar="ID")
    ru.add_argument("--off", metavar="ID")
    po = sub.add_parser("post", help="発信用テキスト（人気順位・購入金額なし）を表示")
    po.add_argument("target", help="race_id（その日の最新の評価）または評価JSONのパス")
    po.add_argument("--short", action="store_true", help="X 向けだけ")
    sub.add_parser("site", help="スマホ用の画面（静的HTML）を site/ に書き出す")
    a = ap.parse_args()

    if a.cmd == "rules":
        from . import custom_rules as CR
        if a.on or a.off:
            p = CR.set_enabled(a.on or a.off, bool(a.on))
            print(f"{'オン' if a.on else 'オフ'}にしました: {p}")
        try:
            rs = CR.load_rules(include_disabled=True)
        except CR.RuleError as e:
            raise SystemExit(f"ルールにエラーがあります: {e}")
        if not rs:
            print("補正ルールはまだありません（見本: config/custom_rules/_example.yaml）")
        for r in rs:
            print(f"[{'オン' if r.enabled else 'オフ'}] {r.id}: {r.title}　→ {r.describe_effect()}")
            print(f"       出典: {', '.join(r.source)}" + (f"　追加: {r.added}" if r.added else ""))
        return

    if a.cmd == "post":
        import json
        from pathlib import Path
        from .config import DATA_DIR
        from .post import posts
        p = Path(a.target)
        if not p.exists():
            found = sorted((DATA_DIR / "evaluations").glob(f"*/{a.target}_*.json"))
            if not found:
                raise SystemExit(f"{a.target} の評価が見つかりません")
            p = found[-1]
        out = posts(json.loads(p.read_text(encoding="utf-8")))
        print(out["short"] if a.short else out["short"] + "\n\n" + "=" * 20 + "\n\n" + out["long"])
        return

    if a.cmd == "site":
        from .site import build
        out = build()
        print(f"書き出し: {out / 'index.html'}")
        return

    if a.cmd == "settle":
        import json
        from . import records
        from .auto import settle_day
        settle_day(a.date)
        print(json.dumps(records.summary(records.load()), ensure_ascii=False))
        return

    if a.cmd == "auto":
        from .auto import run, settle_day
        from .models import now_jst
        if a.settle:
            settle_day(a.date or now_jst().strftime("%Y-%m-%d"))
        else:
            run(dry_run=a.dry_run)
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
