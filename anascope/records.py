"""記録：判定・印・買い目・結果・払戻・回収率・的中率・外れた理由。

data/records/records.jsonl に1レース1行で追記する（同じ race_id は最新で上書き扱い）。
"""
from __future__ import annotations

import json
from pathlib import Path

from .config import DATA_DIR

PAYOUT_KEY = {"win": "Tansho", "place": "Fukusho", "wide": "Wide", "umaren": "Umaren",
              "sanrenpuku": "Fuku3", "sanrentan": "Tan3"}
ORDERED = {"sanrentan"}
RECORDS = DATA_DIR / "records" / "records.jsonl"


def settle_ticket(kind: str, horses, stake: int, payouts: dict) -> int:
    """払戻額（円）。払戻は100円あたりの表示なので stake/100 を掛ける。"""
    for p in payouts.get(PAYOUT_KEY[kind], []):
        nums = p["numbers"]
        hit = list(nums) == list(horses) if kind in ORDERED else sorted(nums) == sorted(horses)
        if hit:
            return p["yen"] * stake // 100
    return 0


def settle(evaluation: dict, result: dict) -> dict:
    tickets = []
    for t in evaluation.get("tickets", []):
        pay = settle_ticket(t["kind"], t["horses"], t["stake"], result["payouts"])
        tickets.append(t | {"payout": pay})
    stake = sum(t["stake"] for t in tickets)
    paid = sum(t["payout"] for t in tickets)
    finish = {r["umaban"]: r["finish"] for r in result["rows"]}
    H = {h["umaban"]: h for h in evaluation.get("horses", [])}
    winner = next((r["umaban"] for r in result["rows"] if r["finish"] == 1), None)
    return {
        "race_id": evaluation["race_id"], "date": evaluation["card"]["date"],
        "race": f"{evaluation['card']['venue']}{evaluation['card']['race_no']}R {evaluation['card']['name']}",
        "verdict": evaluation["verdict"], "ana_total": (evaluation.get("ana") or {}).get("total"),
        "honmei": evaluation.get("honmei"), "honmei_finish": finish.get(evaluation.get("honmei")),
        "ev_horses": evaluation.get("all_ev", []),
        "ev_horses_finish": {u: finish.get(u) for u in evaluation.get("all_ev", [])},
        "winner": winner, "winner_ai_prob": H.get(winner, {}).get("win_prob"),
        "winner_popularity": H.get(winner, {}).get("popularity"),
        "tickets": tickets, "stake": stake, "payout": paid, "hit": paid > 0,
        "actual_stake": None, "actual_payout": None,   # 実際に買った金額は後から入力
        "miss_reason": None,                           # 外れた理由（振り返りで入力）
        "backtest": evaluation.get("backtest", False),
    }


def append(record: dict, path: Path = RECORDS) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def load(path: Path = RECORDS) -> list[dict]:
    if not path.exists():
        return []
    latest = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            latest[(r["race_id"], r.get("backtest", False))] = r
    return list(latest.values())


def summary(records: list[dict]) -> dict:
    bought = [r for r in records if r["stake"]]
    stake = sum(r["stake"] for r in bought)
    paid = sum(r["payout"] for r in bought)
    out = {"races": len(records), "bought": len(bought),
           "skipped": len(records) - len(bought),
           "hit_rate": round(sum(r["hit"] for r in bought) / len(bought), 3) if bought else None,
           "roi": round(paid / stake, 3) if stake else None, "stake": stake, "payout": paid}
    for v in ("勝負", "推奨"):
        sub = [r for r in bought if r["verdict"] == v]
        s, p = sum(r["stake"] for r in sub), sum(r["payout"] for r in sub)
        out[v] = {"races": len(sub), "roi": round(p / s, 3) if s else None}
    return out
