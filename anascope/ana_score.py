"""穴スコア（100点）と勝負/推奨/見送りの判定。

入力の upset / bias_fit / course_fit は 0.0〜1.0 の合致度（算出は pipeline 側）。
evs は各馬の期待値（AI勝率×単勝オッズ）。
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .config import rules

MAX = {"波乱度": 25, "バイアス合致": 25, "コース適性": 20, "期待値馬": 30}


@dataclass
class AnaInputs:
    upset: float
    bias_fit: float
    course_fit: float
    evs: list[float]


@dataclass
class AnaScore:
    parts: dict[str, float]
    total: float
    verdict: str
    stake_yen: int
    reasons: list[str] = field(default_factory=list)


def _clip(x: float) -> float:
    return max(0.0, min(1.0, x))


def ev_points(evs: list[float]) -> float:
    cfg = rules()["ana_score"]
    thr = rules()["probability"]["ev_buy_threshold"]
    buys = sorted((e for e in evs if e > thr), reverse=True)
    if not buys:
        return 0.0
    base = next((t["points"] for t in cfg["ev_points"] if buys[0] >= t["min_ev"]), 0)
    return float(min(MAX["期待値馬"], base + cfg["ev_extra_horse_points"] * (len(buys) - 1)))


def ana_score(x: AnaInputs, quality_ok: bool = True) -> AnaScore:
    cfg = rules()["ana_score"]
    thr = rules()["probability"]["ev_buy_threshold"]
    parts = {
        "波乱度": round(MAX["波乱度"] * _clip(x.upset), 1),
        "バイアス合致": round(MAX["バイアス合致"] * _clip(x.bias_fit), 1),
        "コース適性": round(MAX["コース適性"] * _clip(x.course_fit), 1),
        "期待値馬": ev_points(x.evs),
    }
    total = round(sum(parts.values()), 1)
    reasons: list[str] = []
    if not quality_ok:
        return AnaScore(parts, total, "見送り", 0, ["データ品質ゲートに不合格"])
    if not any(e > thr for e in x.evs):
        return AnaScore(parts, total, "見送り", 0, [f"期待値{thr}超の馬がいない"])
    if total >= cfg["thresholds"]["shobu"]:
        return AnaScore(parts, total, "勝負", cfg["stakes_yen"]["shobu"], reasons)
    if total >= cfg["thresholds"]["suisho"]:
        return AnaScore(parts, total, "推奨", cfg["stakes_yen"]["suisho"], reasons)
    return AnaScore(parts, total, "見送り", 0, [f"穴スコア{total}点（{cfg['thresholds']['suisho']}点未満）"])
