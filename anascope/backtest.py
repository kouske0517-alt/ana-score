"""バックテスト：終了済みレースを当時の条件で評価し、結果と照合してモデルの較正を確認する。"""
from __future__ import annotations

import json
import math
import traceback

from . import records
from .config import DATA_DIR, rules
from .pipeline import evaluate_race
from .probability import win_probs_from_scores
from .sources import netkeiba_fetch as nf
from .sources import netkeiba_parse as npz

BT_RECORDS = DATA_DIR / "records" / "backtest.jsonl"
BT_HORSES = DATA_DIR / "records" / "backtest_horses.jsonl"


def run(dates: list[str], race_nos: list[int], with_trends: bool = True, log=print) -> None:
    for d in dates:
        races = [r for r in npz.parse_race_list(nf.fetch_race_list(d, past_ok=True)) if r["race_no"] in race_nos]
        for meta in races:
            rid = meta["race_id"]
            if any(r["race_id"] == rid for r in records.load(BT_RECORDS)):
                continue
            try:
                ev = evaluate_race(rid, with_trends=with_trends, backtest=True)
                res = npz.parse_result(nf.fetch_result(rid))
                if not res.get("available"):
                    log(f"{rid}: 結果ページ未公開")
                    continue
                rec = records.settle(ev, res)
                records.append(rec, BT_RECORDS)
                fin = {r["umaban"]: r["finish"] for r in res["rows"]}
                with open(BT_HORSES, "a", encoding="utf-8") as f:
                    for h in ev.get("horses", []):
                        f.write(json.dumps({"race_id": rid, "umaban": h["umaban"], "score": h["score"],
                                            "win_prob": h["win_prob"], "win_odds": h["win_odds"],
                                            "popularity": h["popularity"], "thin": h.get("thin"),
                                            "finish": fin.get(h["umaban"]), "ev": h["ev"]}, ensure_ascii=False) + "\n")
                log(f"{rid} {meta['venue']}{meta['race_no']}R {meta['name']}: {ev['verdict']} "
                    f"賭け{rec['stake']}円 払戻{rec['payout']}円")
            except Exception as e:
                log(f"{rid}: 失敗 {e}")
                traceback.print_exc()


def _horses():
    if not BT_HORSES.exists():
        return {}
    by = {}
    for line in BT_HORSES.read_text(encoding="utf-8").splitlines():
        h = json.loads(line)
        by.setdefault(h["race_id"], {})[h["umaban"]] = h
    return by


def calibration(temps=(4, 6, 8, 10, 12, 15, 20, 30)) -> dict:
    """勝ち馬に付けた確率の対数損失。小さいほど良い。市場（単勝オッズから控除を除いた確率）と比較。"""
    races = [r for r in _horses().values() if any(h["finish"] == 1 for h in r.values())
             and all(h["win_odds"] for h in r.values())]
    out = {"races": len(races)}
    if not races:
        return out
    def ll(probs_list):
        return -sum(math.log(max(p, 1e-6)) for p in probs_list) / len(probs_list)
    mkt = []
    for r in races:
        inv = {u: 1 / h["win_odds"] for u, h in r.items()}
        z = sum(inv.values())
        w = next(u for u, h in r.items() if h["finish"] == 1)
        mkt.append(inv[w] / z)
    out["market_logloss"] = round(ll(mkt), 4)
    out["uniform_logloss"] = round(ll([1 / len(r) for r in races]), 4)
    for t in temps:
        ps = []
        for r in races:
            p = win_probs_from_scores({u: h["score"] for u, h in r.items()}, t)
            w = next(u for u, h in r.items() if h["finish"] == 1)
            ps.append(p[w])
        out[f"model_T{t}"] = round(ll(ps), 4)
    # 期待値1.3超（根拠十分）の単勝を全部100円買った場合
    bets = [(h, h["finish"] == 1) for r in races for h in r.values()
            if h["ev"] and h["ev"] > rules()["probability"]["ev_buy_threshold"] and not h.get("thin")]
    if bets:
        out["ev_win_bets"] = len(bets)
        out["ev_win_hits"] = sum(hit for _, hit in bets)
        out["ev_win_roi"] = round(sum(h["win_odds"] for h, hit in bets if hit) / len(bets), 3)
    return out


def report() -> str:
    recs = records.load(BT_RECORDS)
    s = records.summary(recs)
    c = calibration()
    return json.dumps({"summary": s, "calibration": c}, ensure_ascii=False, indent=1)
