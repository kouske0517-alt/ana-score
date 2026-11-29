"""手順3,4,7の部品：各馬の要素スコア（0〜1）。オッズ・人気は一切使わない。

データが無い要素は None を返し、合成時は中立(0.5)として扱い「データなし」と明記する。
"""
from __future__ import annotations

import re
from typing import Optional

from .classes import is_jra, level_from_grade_or_name
from .models import HorsePast, PastRun

RECENCY = [1.0, 0.85, 0.7, 0.55, 0.4]


# ---------------------------------------------------------------- 近走内容
def run_performance(r: PastRun, today_lv: Optional[int]) -> Optional[float]:
    if r.finish is None:
        return None
    jra = is_jra(r.venue)
    margin = r.margin_sec
    if margin == 0.0 and r.finish != 1 and (not jra or r.finish >= 3):
        margin = None  # 海外走は着順に関係なく(0.0)表示になる。JRAでも3着以下の0.0は不自然なので使わない
    if margin is not None:
        base = 1.0 - min(max(margin, 0.0), 2.0) / 2.0          # 勝ち/0秒差=1、2秒差以上=0
        if r.finish == 1:
            base = 1.0
    else:
        base = max(0.0, 1.0 - (r.finish - 1) / max((r.field_size or 10) - 1, 1))
    # 海外・地方のクラスは JRA と同じ物差しで比べられないので、クラス補正をしない
    lv = level_from_grade_or_name(r.grade, r.race_name) if jra else None
    if lv is not None and today_lv is not None:
        base += 0.08 * (lv - today_lv)  # 格上で走れていれば加点、格下なら減点
    return max(0.0, min(1.0, base))


def form_score(hp: HorsePast | None, today_lv: Optional[int]) -> tuple[Optional[float], list[str]]:
    if not hp or not hp.runs:
        return None, ["過去走なし"]
    vals = []
    for w, r in zip(RECENCY, hp.runs[:5]):
        v = run_performance(r, today_lv)
        if v is not None:
            vals.append((v, w))
    if not vals:
        return None, ["評価できる過去走なし"]
    s = sum(v * w for v, w in vals) / sum(w for _, w in vals)
    notes = []
    best = [r for r in hp.runs[:5] if r.finish is not None and r.finish <= 3]
    if best:
        notes.append(f"近5走で3着以内{len(best)}回")
    else:
        notes.append("近5走で3着以内なし")
    return round(s, 3), notes


# ---------------------------------------------------------------- コース・距離適性（全戦歴）
def course_aptitude(history: list[dict], venue_code_name: str, surface: str, distance: Optional[int]
                    ) -> tuple[Optional[float], list[str], dict]:
    """同じ芝ダ・距離±200mでの3着内率（同競馬場は2倍の重み）。事前分布で縮小。"""
    flags = {}
    jra_hist = [h for h in history if is_jra(venue_name_from_raw(h.get("venue_raw", "")))]
    same_surface = [h for h in jra_hist if h["surface"] == surface and h["finish"] is not None]
    flags["first_surface"] = bool(history) and not any(h["surface"] == surface for h in history)
    if not history:
        return None, ["全戦歴なし"], flags
    if flags["first_surface"]:
        return None, [f"初{'ダート' if surface == 'ダ' else '芝' if surface == '芝' else surface}（全{len(history)}戦を確認）"], flags
    num = den = 0.0
    n_same = 0
    for h in same_surface:
        if distance and h["distance"] and abs(h["distance"] - distance) > 200:
            continue
        w = 2.0 if venue_code_name and venue_code_name in (h.get("venue_raw") or "") else 1.0
        num += w * (h["finish"] <= 3)
        den += w
        n_same += 1
    prior_rate, prior_n = 0.25, 3.0
    rate = (num + prior_rate * prior_n) / (den + prior_n)
    notes = [f"JRAの同条件(芝ダ・±200m) {n_same}戦"]
    return round(min(1.0, rate / 0.6), 3), notes, flags


# ---------------------------------------------------------------- 枠
def frame_score(waku: Optional[int], umaban: Optional[int], n: int, trends: Optional[dict],
                bias: Optional[dict]) -> tuple[Optional[float], list[str]]:
    if not umaban:
        return None, ["馬番未確定"]
    parts, notes = [], []
    if trends and trends.get("editions", 0) >= 5:
        key = "waku_inner" if (waku or 0) <= 3 else "waku_mid" if (waku or 0) <= 6 else "waku_outer"
        top, tot, rate = trends["top3_rate"][key]
        if rate is not None and tot >= 10:
            avg = 3 / max(n, 3)
            parts.append(max(0.0, min(1.0, 0.5 + (rate - avg) * 2)))
            notes.append(f"過去の{ {'waku_inner':'内枠(1-3)','waku_mid':'中枠(4-6)','waku_outer':'外枠(7-8)'}[key] }3着内率 {rate:.0%}（{top}/{tot}）")
    if bias and bias.get("in_out") is not None and bias.get("reliable"):
        pos = (umaban - 1) / max(n - 1, 1) - 0.5        # -0.5=最内
        parts.append(max(0.0, min(1.0, 0.5 - pos * bias["in_out"] * 4)))
        notes.append(f"当日バイアス {bias['in_out_label']}")
    if not parts:
        return None, ["枠の傾向データなし"]
    return round(sum(parts) / len(parts), 3), notes


# ---------------------------------------------------------------- 血統（今回の条件に合うか）
def blood_score(sire_stats: dict, surface: str, distance: Optional[int], sire_name: str
                ) -> tuple[Optional[float], list[str]]:
    if not sire_stats or surface not in ("芝", "ダ"):
        return None, ["血統データなし"]
    ts, tw = sire_stats.get("turf_starts") or 0, sire_stats.get("turf_wins") or 0
    ds, dw = sire_stats.get("dirt_starts") or 0, sire_stats.get("dirt_wins") or 0
    if ts + ds < 50:
        return None, [f"父{sire_name}の産駒データが少ない"]
    tr, dr = (tw / ts if ts else 0), (dw / ds if ds else 0)
    mine, other = (tr, dr) if surface == "芝" else (dr, tr)
    surf = 0.5 + max(-0.5, min(0.5, (mine - other) / max(mine + other, 1e-9)))
    avg = sire_stats.get("avg_dist_turf" if surface == "芝" else "avg_dist_dirt")
    notes = [f"父{sire_name}: 芝勝率{tr:.1%} / ダ勝率{dr:.1%}"]
    if avg and distance:
        dist = max(0.0, 1 - abs(distance - avg) / 800)
        notes.append(f"産駒平均距離({surface}) {avg:.0f}m")
        return round(0.6 * surf + 0.4 * dist, 3), notes
    return round(surf, 3), notes


# ---------------------------------------------------------------- バイアス合致（脚質×前後、馬番×内外）
def bias_fit(early_ratio: Optional[float], umaban: Optional[int], n: int, bias: Optional[dict]
             ) -> tuple[Optional[float], list[str]]:
    if not bias or not bias.get("reliable"):
        return None, ["バイアス判定のサンプル不足"]
    parts = []
    if early_ratio is not None and bias.get("front_back") is not None:
        pos = early_ratio - 0.5                         # -0.5=前
        parts.append(0.5 + max(-0.5, min(0.5, pos * bias["front_back"] * 4)))
    if umaban and bias.get("in_out") is not None:
        pos = (umaban - 1) / max(n - 1, 1) - 0.5
        parts.append(0.5 + max(-0.5, min(0.5, pos * bias["in_out"] * 4)))
    if not parts:
        return None, ["脚質・馬番が不明"]
    return round(sum(parts) / len(parts), 3), [f"{bias['in_out_label']}・{bias['front_back_label']}（{bias['races']}R）"]


def winless(history: list[dict]) -> bool:
    return bool(history) and not any(h["finish"] == 1 for h in history)


def has_recent_top(hp: HorsePast | None, top: int) -> bool:
    return bool(hp) and any(r.finish is not None and r.finish <= top for r in hp.runs[:5])


def venue_name_from_raw(raw: str) -> str:
    m = re.search(r"\d*([^\d]+)\d*", raw or "")
    return m.group(1) if m else ""


def overseas_share(hp: HorsePast | None, n: int = 5) -> float:
    runs = (hp.runs if hp else [])[:n]
    return sum(1 for r in runs if not is_jra(r.venue)) / len(runs) if runs else 0.0
