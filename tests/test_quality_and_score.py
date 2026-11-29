from datetime import datetime
from zoneinfo import ZoneInfo

from anascope.ana_score import AnaInputs, ana_score
from anascope.models import Entry, HorsePast, OddsSnapshot, PastRun, RaceCard
from anascope.quality import check_quality

JST = ZoneInfo("Asia/Tokyo")


def _entry(i, umaban=True):
    return Entry(horse_id=f"{i:010d}", name=f"馬{i}", waku=(i + 1) // 2 if umaban else None,
                 umaban=i if umaban else None, sex_age="牡4", weight_carried=57.0, jockey="J", trainer="T")


def _run():
    return PastRun(date="2026-10-01", venue="東京", race_name="R", grade="", surface="芝", distance=2000,
                   course_note="", going="良", field_size=16, umaban=1, popularity=1, finish=1, finish_raw="1",
                   jockey="J", weight_carried=57.0, passing="1-1", last3f=34.0, body_weight="480(0)",
                   winner_or_second="X", margin_raw="(0.0)", margin_sec=0.0, margin_ambiguous=False)


def _card(n=8, umaban=True):
    return RaceCard(race_id="202605050812", date="2026-11-29", venue="東京", race_no=12, name="T",
                    post_time="15:40", surface="芝", distance=2400, direction="左", course_note="C",
                    going="良", weather="晴", class_text="オープン", field_size=n,
                    entries=[_entry(i, umaban) for i in range(1, n + 1)])


def _past(card):
    return {e.horse_id: HorsePast(e.horse_id, e.name, "父", "母", "母父", [_run()]) for e in card.entries}


def _odds(card, kind="live", official="2026-11-29 15:00:00"):
    return OddsSnapshot(kind=kind, status_raw="middle", official_at=official, fetched_at="2026-11-29T15:00:05+09:00",
                        win={e.umaban: 10.0 for e in card.entries}, popularity={e.umaban: e.umaban for e in card.entries})


AT = datetime(2026, 11, 29, 15, 10, tzinfo=JST)


def test_clean_race_passes():
    c = _card()
    q = check_quality(c, _past(c), _odds(c), AT)
    assert q.ok, q.blockers


def test_forecast_odds_blocks():
    c = _card()
    q = check_quality(c, _past(c), _odds(c, kind="forecast"), AT)
    assert not q.ok and any("予想オッズ" in b for b in q.blockers)


def test_stale_odds_blocks():
    c = _card()
    q = check_quality(c, _past(c), _odds(c, official="2026-11-29 14:00:00"), AT)
    assert not q.ok and any("古い" in b for b in q.blockers)


def test_missing_odds_blocks():
    c = _card()
    q = check_quality(c, _past(c), None, AT)
    assert not q.ok


def test_unfixed_waku_blocks():
    c = _card(umaban=False)
    q = check_quality(c, _past(c), None, AT)
    assert any("枠順" in b for b in q.blockers)


def test_odds_umaban_mismatch_blocks():
    c = _card()
    o = _odds(c)
    del o.win[3]
    q = check_quality(c, _past(c), o, AT)
    assert any("馬番" in b for b in q.blockers)


def test_missing_past_blocks_unless_confirmed_debut():
    c = _card()
    p = _past(c)
    p[c.entries[0].horse_id].runs = []
    assert not check_quality(c, p, _odds(c), AT).ok
    # 全戦歴で0戦と確認できれば新馬として通す
    q = check_quality(c, p, _odds(c), AT, career_runs={c.entries[0].horse_id: 0})
    assert q.ok, q.blockers


def test_name_mismatch_blocks():
    c = _card()
    p = _past(c)
    p[c.entries[0].horse_id].name = "父"
    assert any("馬名" in b for b in check_quality(c, p, _odds(c), AT).blockers)


def test_ana_score_verdicts():
    s = ana_score(AnaInputs(upset=1.0, bias_fit=1.0, course_fit=1.0, evs=[2.5, 1.5]))
    assert s.verdict == "勝負" and s.stake_yen == 3000 and s.total <= 100
    s = ana_score(AnaInputs(upset=0.6, bias_fit=0.6, course_fit=0.6, evs=[1.4]))
    assert s.verdict in ("推奨", "見送り")
    assert 0 <= s.total <= 100


def test_ana_score_no_ev_horse_is_always_skip():
    s = ana_score(AnaInputs(upset=1.0, bias_fit=1.0, course_fit=1.0, evs=[1.2, 1.0]))
    assert s.verdict == "見送り" and s.stake_yen == 0
    assert "期待値1.3超の馬がいない" in s.reasons[0]


def test_ana_score_quality_failure_forces_skip():
    s = ana_score(AnaInputs(upset=1.0, bias_fit=1.0, course_fit=1.0, evs=[3.0]), quality_ok=False)
    assert s.verdict == "見送り" and s.stake_yen == 0


def test_scratched_horse_odds_are_ignored():
    c = _card()
    c.entries[2].scratched = True
    o = _odds(c)
    o.win[3] = 999.9  # netkeiba は取消馬にも値を返す
    assert check_quality(c, _past(c), o, AT).ok
