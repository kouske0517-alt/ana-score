"""手順2：過去10年の傾向（重賞・特別戦のみ）。

過去の同レースは「各年の同じ週末のレース一覧」からレース名で探す（netkeibaのレース検索は自動取得不可）。
取得できた年だけで集計し、何年分かを必ず表示する。血統・前走の傾向は未対応（取得量が多いため）。
"""
from __future__ import annotations

import re
import statistics
from datetime import date, timedelta

from .sources import netkeiba_fetch as nf
from .sources import netkeiba_parse as npz


def _norm(name: str) -> str:
    n = re.sub(r"\(.*?\)|（.*?）", "", name)
    return n.replace("ステークス", "S").replace("カップ", "C").replace("Ｓ", "S").replace("Ｃ", "C").strip()


def find_past_editions(race_name: str, race_date: str, venue: str, years: int = 10) -> list[str]:
    """同名レースの過去 race_id を探す。見つからない年は飛ばす。"""
    d0 = date.fromisoformat(race_date)
    target = _norm(race_name)
    found = []
    for y in range(1, years + 1):
        try:
            base = d0.replace(year=d0.year - y)
        except ValueError:
            base = d0.replace(year=d0.year - y, day=28)
        # 同じ曜日に合わせ、近い週末から順に探す
        shift = (d0.weekday() - base.weekday()) % 7
        if shift > 3:
            shift -= 7
        cand = base + timedelta(days=shift)
        hit = None
        for off in (0, -7, 7, -1, 6, -8, 1, -6, 8, -14, 14):
            dd = cand + timedelta(days=off)
            try:
                races = npz.parse_race_list(nf.fetch_race_list(dd.strftime("%Y%m%d"), past_ok=True))
            except Exception:
                continue
            for r in races:
                if _norm(r["name"]) == target:
                    hit = r["race_id"]
                    break
            if hit:
                break
        if hit:
            found.append(hit)
    return found


def _ratio(pos, n):
    return None if pos is None or not n else (pos - 1) / max(n - 1, 1)


def summarize(results: list[dict]) -> dict:
    """結果ページ群 → 傾向。各値は (該当数, 母数) を残す。"""
    fav_win = fav_n = 0
    trio_pay, first3f, win_c4 = [], [], []
    top3 = {"waku_inner": 0, "waku_mid": 0, "waku_outer": 0, "front": 0, "mid": 0, "back": 0}
    runners = {k: 0 for k in top3}
    ages_top3, weights_top3, pop_top3 = [], [], []
    for res in results:
        rows = [r for r in res["rows"] if r["finish"]]
        n = len(rows)
        if not n:
            continue
        fav = next((r for r in rows if r["popularity"] == 1), None)
        if fav:
            fav_n += 1
            fav_win += fav["finish"] == 1
        for t in res["payouts"].get("Fuku3", []):
            trio_pay.append(t["yen"])
        if len(res["laps"]) >= 2:
            cum = res["laps"][1].split()
            heads = res["laps"][0].split()
            if "600m" in heads:
                first3f.append(_t(cum[heads.index("600m")]))
        for r in rows:
            wk = r["waku"] or 0
            wkey = "waku_inner" if wk <= 3 else "waku_mid" if wk <= 6 else "waku_outer"
            c4 = _ratio(r.get("corner4_pos"), n)
            skey = None if c4 is None else "front" if c4 <= 0.25 else "mid" if c4 <= 0.6 else "back"
            runners[wkey] += 1
            if skey:
                runners[skey] += 1
            if r["finish"] <= 3:
                top3[wkey] += 1
                if skey:
                    top3[skey] += 1
                m = re.search(r"(\d+)", r.get("sex_age", ""))
                if m:
                    ages_top3.append(int(m.group(1)))
                if r.get("weight_carried"):
                    weights_top3.append(r["weight_carried"])
                if r["popularity"]:
                    pop_top3.append(r["popularity"])
            if r["finish"] == 1 and c4 is not None:
                win_c4.append(c4)
    rate = lambda k: (top3[k], runners[k], round(top3[k] / runners[k], 3) if runners[k] else None)
    return {
        "editions": len(results),
        "fav_win": (fav_win, fav_n),
        "trio_median_yen": statistics.median(trio_pay) if trio_pay else None,
        "first3f_median": round(statistics.median([x for x in first3f if x]), 1) if any(first3f) else None,
        "winner_c4_ratio_mean": round(statistics.mean(win_c4), 3) if win_c4 else None,
        "top3_rate": {k: rate(k) for k in top3},
        "top3_age": dict(sorted({a: ages_top3.count(a) for a in set(ages_top3)}.items())),
        "top3_popularity": dict(sorted({p: pop_top3.count(p) for p in set(pop_top3)}.items())),
        "top3_weight_mean": round(statistics.mean(weights_top3), 1) if weights_top3 else None,
        "not_covered": ["血統の傾向", "前走レースの傾向"],
    }


def _t(s: str):
    m = re.match(r"(?:(\d+):)?(\d+\.\d)", s or "")
    if not m:
        return None
    return (int(m.group(1)) * 60 if m.group(1) else 0) + float(m.group(2))


def race_trends(race_name: str, race_date: str, venue: str, surface: str, distance: int | None,
                years: int = 10) -> dict:
    ids = find_past_editions(race_name, race_date, venue, years)
    results = []
    for rid in ids:
        try:
            res = npz.parse_result(nf.fetch_result(rid))
        except Exception:
            continue
        if res.get("available"):
            res["race_id"] = rid
            results.append(res)
    # 改修などで芝ダ・距離が違う年は傾向に混ぜない
    same = [r for r in results if r["meta"]["surface"] == surface and r["meta"]["distance"] == distance]
    s = summarize(same)
    s["race_ids"] = [r["race_id"] for r in same]
    s["excluded_other_condition"] = [r["race_id"] for r in results if r not in same]
    s["years_requested"] = years
    return s
