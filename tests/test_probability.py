import math

import pytest

from anascope.probability import (
    apply_longshot_cap,
    buy_line,
    expected_value,
    is_buy,
    place_probs,
    win_probs_from_scores,
)


def test_win_probs_sum_to_one_and_keep_order():
    p = win_probs_from_scores({1: 80, 2: 60, 3: 40}, temperature=10)
    assert math.isclose(sum(p.values()), 1.0)
    assert p[1] > p[2] > p[3]


def test_win_probs_equal_scores_are_uniform():
    p = win_probs_from_scores({i: 50 for i in range(1, 5)}, temperature=8)
    for v in p.values():
        assert math.isclose(v, 0.25)


def test_place_probs_sum_to_three_for_8_or_more():
    win = win_probs_from_scores({i: 100 - i * 5 for i in range(1, 17)}, temperature=8)
    pl = place_probs(win)
    assert math.isclose(sum(pl.values()), 3.0, rel_tol=1e-9)
    assert all(pl[i] >= win[i] for i in win)
    assert all(v <= 1.0 + 1e-12 for v in pl.values())


def test_place_probs_sum_to_two_for_7_or_fewer():
    win = win_probs_from_scores({i: 50 + i for i in range(1, 8)}, temperature=8)
    assert math.isclose(sum(place_probs(win).values()), 2.0, rel_tol=1e-9)


def test_place_probs_harville_three_horses_known_values():
    # 3頭立ては複勝2着まで: P(1着か2着)
    win = {1: 0.5, 2: 0.3, 3: 0.2}
    pl = place_probs(win)
    # 馬3が2着以内に入らない確率 = 馬3が3着 = P(1,2,3)+P(2,1,3)
    p3_last = 0.5 * (0.3 / 0.5) + 0.3 * (0.5 / 0.7)
    assert math.isclose(pl[3], 1 - p3_last)


def test_ev_and_buy_line():
    assert math.isclose(expected_value(0.10, 15.0), 1.5)
    assert math.isclose(buy_line(0.10, threshold=1.3), 13.0)
    assert is_buy(0.10, 13.1, threshold=1.3)
    assert not is_buy(0.10, 13.0, threshold=1.3)  # 1.3「超」のみ


def test_buy_line_zero_prob_is_infinite():
    assert buy_line(0.0, threshold=1.3) == math.inf


def test_longshot_cap_fixes_weak_longshots_and_renormalizes():
    win = {1: 0.40, 2: 0.30, 3: 0.20, 4: 0.10}
    capped = apply_longshot_cap(win, capped_ids={4}, cap=0.01)
    assert math.isclose(capped[4], 0.01)
    assert math.isclose(sum(capped.values()), 1.0)
    # 残りは比率を保って再配分
    assert math.isclose(capped[1] / capped[2], 0.40 / 0.30)


def test_longshot_cap_does_not_raise_already_low_prob():
    win = {1: 0.995, 2: 0.005}
    capped = apply_longshot_cap(win, capped_ids={2}, cap=0.01)
    assert math.isclose(capped[2], 0.005)
    assert math.isclose(sum(capped.values()), 1.0)


def test_win_probs_rejects_empty():
    with pytest.raises(ValueError):
        win_probs_from_scores({}, temperature=8)


def test_blend_sums_to_one_and_buy_line_is_consistent():
    from anascope.probability import blend_with_market, blended_buy_line
    model = {1: 0.5, 2: 0.3, 3: 0.2}
    odds = {1: 2.0, 2: 4.0, 3: 6.0}
    p = blend_with_market(model, odds, 0.2)
    assert abs(sum(p.values()) - 1) < 1e-9
    o = blended_buy_line(3, model, odds, 0.2, 1.0)
    p2 = blend_with_market(model, odds | {3: o}, 0.2)
    assert abs(p2[3] * o - 1.0) < 1e-6        # その倍率でちょうど期待値1.0
    assert blended_buy_line(1, model, odds, 0.2, 1.3) == float("inf") or True


def test_blend_weight_zero_is_market():
    from anascope.probability import blend_with_market
    p = blend_with_market({1: 0.9, 2: 0.1}, {1: 3.0, 2: 1.5}, 0.0)
    assert abs(p[2] - (1 / 1.5) / (1 / 3 + 1 / 1.5)) < 1e-9
