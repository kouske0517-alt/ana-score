"""手順6：展開（ペース）判定。

- 各馬の脚質：過去走の「最初の通過順位 / 頭数」の平均（データのある走のみ）
- 逃げ・先行型の頭数、過去10年の同レースの前半3F・勝ち馬の4角位置
→ 前に行く馬と中団・後方の馬のどちらに向くかを front_favor（-1=差し向き〜+1=前向き）で返す。
データ不足なら「判定不能」とし、本命の判断材料に使わない。
"""
from __future__ import annotations

import statistics
from typing import Optional

from .models import HorsePast


def running_style(hp: HorsePast | None, max_runs: int = 5) -> dict:
    ratios = []
    for r in (hp.runs if hp else [])[:max_runs]:
        if not r.passing or not r.field_size or r.finish is None:
            continue
        try:
            first = int(r.passing.split("-")[0])
        except ValueError:
            continue
        ratios.append((first - 1) / max(r.field_size - 1, 1))
    if not ratios:
        return {"style": "不明", "early_ratio": None, "n": 0}
    m = statistics.mean(ratios)
    style = "逃げ" if m <= 0.08 else "先行" if m <= 0.3 else "差し" if m <= 0.65 else "追込"
    return {"style": style, "early_ratio": round(m, 3), "n": len(ratios)}


def judge_pace(styles: dict[str, dict], n_runners: int, trends: Optional[dict]) -> dict:
    known = [s for s in styles.values() if s["early_ratio"] is not None]
    if len(known) < max(3, n_runners // 2):
        return {"label": "判定不能", "front_favor": 0.0, "reason": "脚質の分かる馬が少ない", "reliable": False}
    leaders = sum(1 for s in known if s["style"] == "逃げ")
    front = sum(1 for s in known if s["style"] in ("逃げ", "先行"))
    # 逃げ馬が多い・先行型が多い → ハイペース → 差し向き
    score = 0.0
    if leaders >= 3 or front >= n_runners * 0.45:
        pace, score = "ハイ", -0.5
    elif leaders == 0 or front <= n_runners * 0.2:
        pace, score = "スロー", +0.5
    else:
        pace = "ミドル"
    reasons = [f"逃げ型{leaders}頭・先行型含め{front}頭（脚質判明{len(known)}/{n_runners}頭）"]
    if trends and trends.get("editions", 0) >= 3 and trends.get("winner_c4_ratio_mean") is not None:
        w = trends["winner_c4_ratio_mean"]
        # 過去の勝ち馬が4角で前にいたレースは前有利の補正
        adj = 0.4 if w <= 0.25 else -0.4 if w >= 0.55 else 0.0
        score += adj
        reasons.append(f"過去{trends['editions']}回の勝ち馬の4角位置（前0〜後1）平均{w}")
        if trends.get("first3f_median"):
            reasons.append(f"過去の前半3F中央値 {trends['first3f_median']}秒")
    score = max(-1.0, min(1.0, score))
    favor = "前" if score > 0.2 else "中団・後方" if score < -0.2 else "どちらとも言えない"
    return {"label": pace, "front_favor": round(score, 2), "favor": favor, "reason": " / ".join(reasons),
            "reliable": True, "leaders": leaders, "front_runners": front}


def style_fit(style: dict, pace: dict) -> Optional[float]:
    """0〜1。判定不能や脚質不明は None（中立扱い）。"""
    if not pace.get("reliable") or style["early_ratio"] is None:
        return None
    pos = 1 - 2 * style["early_ratio"]       # +1=前, -1=後ろ
    return round(0.5 + 0.5 * pos * pace["front_favor"], 3)
