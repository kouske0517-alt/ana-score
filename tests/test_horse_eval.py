from anascope.horse_eval import overseas_share, run_performance
from anascope.models import HorsePast, PastRun


def run(venue="東京", finish=5, margin=0.0, grade="GI", name="R"):
    return PastRun(date="2026-10-01", venue=venue, race_name=name, grade=grade, surface="芝", distance=2400,
                   course_note="", going="良", field_size=16, umaban=1, popularity=None, finish=finish,
                   finish_raw=str(finish), jockey="J", weight_carried=58.0, passing="", last3f=None,
                   body_weight="", winner_or_second="", margin_raw=f"({margin})", margin_sec=margin,
                   margin_ambiguous=False)


def test_overseas_zero_margin_is_not_treated_as_photo_finish():
    # netkeiba は海外走の着差を着順に関係なく (0.0) で出す → 14着が勝ち同然にならないこと
    v = run_performance(run(venue="パリロンシャン", finish=14, margin=0.0), today_lv=9)
    assert v < 0.3


def test_overseas_grade_gets_no_class_bonus():
    jra = run_performance(run(venue="東京", finish=1, margin=-0.2, grade="GI"), today_lv=7)
    abroad = run_performance(run(venue="チリ", finish=1, margin=0.0, grade="GI"), today_lv=7)
    assert jra == 1.0 and abroad == 1.0          # 勝ち自体は評価
    lower = run_performance(run(venue="チリ", finish=2, margin=0.0, grade="GI"), today_lv=9)
    jra_lower = run_performance(run(venue="東京", finish=2, margin=0.1, grade="GIII"), today_lv=9)
    assert lower > 0 and jra_lower < 1.0


def test_jra_photo_finish_second_is_kept():
    assert run_performance(run(venue="東京", finish=2, margin=0.0, grade="GI"), today_lv=9) == 1.0


def test_overseas_share():
    hp = HorsePast("x", "x", "", "", "", [run(venue="ケルン"), run(venue="アスコット"), run(venue="東京")])
    assert round(overseas_share(hp), 2) == 0.67
