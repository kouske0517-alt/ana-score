"""勝率・複勝率・期待値・買いライン。

ここに渡す能力スコアはオッズと無関係に作られていること（オッズは能力ではない）。
人気（オッズ順位）を使うのは apply_longshot_cap の対象を選ぶ安全弁だけ。
"""
from __future__ import annotations

import math
from itertools import permutations
from typing import Hashable, Iterable, Mapping

Key = Hashable


def win_probs_from_scores(scores: Mapping[Key, float], temperature: float) -> dict[Key, float]:
    """能力スコア → AI勝率（softmax）。合計1.0。"""
    if not scores:
        raise ValueError("scores is empty")
    m = max(scores.values())
    ex = {k: math.exp((v - m) / temperature) for k, v in scores.items()}
    z = sum(ex.values())
    return {k: v / z for k, v in ex.items()}


def apply_longshot_cap(win: Mapping[Key, float], capped_ids: Iterable[Key], cap: float) -> dict[Key, float]:
    """根拠の薄い人気薄の勝率を cap 以下に固定し、残りを比率を保って再配分する。"""
    capped_ids = set(capped_ids) & set(win)
    fixed = {k: min(win[k], cap) for k in capped_ids}
    free = {k: v for k, v in win.items() if k not in capped_ids}
    remaining = 1.0 - sum(fixed.values())
    free_total = sum(free.values())
    out = dict(fixed)
    if free_total > 0:
        out.update({k: v / free_total * remaining for k, v in free.items()})
    return out


def place_slots(n_runners: int) -> int:
    """複勝の対象着順数（JRA: 8頭以上3着、5〜7頭2着）。"""
    return 3 if n_runners >= 8 else 2


def place_probs(win: Mapping[Key, float], slots: int | None = None) -> dict[Key, float]:
    """Harville 法で P(slots 着以内) を出す。合計は slots（300% or 200%）。"""
    keys = list(win)
    k = slots if slots is not None else place_slots(len(keys))
    k = min(k, len(keys))
    out = {key: 0.0 for key in keys}
    for order in permutations(keys, k):
        p = 1.0
        rest = 1.0
        for h in order:
            if rest <= 0:
                p = 0.0
                break
            p *= win[h] / rest
            rest -= win[h]
        if p:
            for h in order:
                out[h] += p
    return out


def expected_value(win_prob: float, win_odds: float) -> float:
    return win_prob * win_odds


def buy_line(win_prob: float, threshold: float) -> float:
    """この単勝オッズ『超』なら期待値が threshold を超える。"""
    return math.inf if win_prob <= 0 else threshold / win_prob


def is_buy(win_prob: float, win_odds: float, threshold: float) -> bool:
    return expected_value(win_prob, win_odds) > threshold + 1e-12
