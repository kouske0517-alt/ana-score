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
    a = ap.parse_args()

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
