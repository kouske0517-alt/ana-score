import shutil

import pytest
import yaml

from anascope import custom_rules as CR
from anascope.config import CONFIG_DIR
from anascope.models import Entry

EXAMPLE = CONFIG_DIR / "custom_rules" / "_example.yaml"
NEUTRAL = 0.5
COMPS = {"form": 0.6, "course": None, "frame": 0.5, "blood": 0.4, "bias": None, "pace": 0.5}


class Card:
    surface, venue, distance = "ダ", "東京", 1600


def facts(**kw):
    e = Entry(horse_id="1", name="x", waku=3, umaban=5, sex_age="牡4", weight_carried=57.0,
              jockey="j", trainer="t", body_weight=kw.pop("bw", "512(+4)"), scratched=False)
    base = dict(card=Card, entry=e, flags={"first_surface": True}, career_runs=6,
                sire_stats={"turf_starts": 100, "turf_wins": 10, "dirt_starts": 100, "dirt_wins": 5},
                ped={"sire": "父", "bms": "母父"}, style="先行", class_level=3)
    return CR.horse_facts(**(base | kw))


def example_rule():
    return CR.parse_rule(yaml.safe_load(EXAMPLE.read_text(encoding="utf-8")), str(EXAMPLE))


def test_example_file_is_valid_and_matches_big_first_dirt_horse():
    r = example_rule()
    f = facts()
    assert f["body_weight"] == 512 and f["sire_dirt_win_rate"] == 0.05
    comps, add, applied = CR.apply([r], f, COMPS, NEUTRAL)
    assert comps["course"] == 0.5 and add == 2 and applied and COMPS["course"] is None


def test_any_branch_and_unannounced_weight():
    r = example_rule()
    assert not r.matches(facts(bw=""))                       # 馬体重未発表・ダ勝率5% → どちらも満たさない
    rich = {"turf_starts": 100, "turf_wins": 5, "dirt_starts": 100, "dirt_wins": 12}
    assert r.matches(facts(bw="", sire_stats=rich))          # ダート血統なら体重なしでも合う
    assert not r.matches(facts(flags={"first_surface": False}))


def test_component_add_is_clamped():
    r = CR.parse_rule({"id": "a", "title": "t", "source": "race:1", "when": {"style": "先行"},
                       "effect": {"component_add": {"form": 0.8}}})
    comps, _, _ = CR.apply([r], facts(), COMPS, NEUTRAL)
    assert comps["form"] == 1.0


@pytest.mark.parametrize("bad, msg", [
    ({"when": {"popularity_max": 5}}, "オッズ・人気"),
    ({"when": {"win_odds_min": 10}}, "オッズ・人気"),
    ({"when": {"surfce": "ダ"}}, "ありません"),
    ({"source": []}, "source"),
    ({"effect": {"score_add": 40}}, "-15"),
    ({"effect": {"component_min": {"speed": 0.5}}}, "要素"),
])
def test_invalid_rules_are_rejected(bad, msg):
    base = {"id": "a", "title": "t", "source": "race:1", "when": {"surface": "ダ"}, "effect": {"score_add": 1}}
    with pytest.raises(CR.RuleError, match=msg):
        CR.parse_rule(base | bad)


def test_load_toggle_and_duplicate_ids(tmp_path):
    shutil.copy(EXAMPLE, tmp_path / "_example.yaml")
    assert CR.load_rules(tmp_path) == []                     # _ で始まる見本は読まない
    shutil.copy(EXAMPLE, tmp_path / "first_dirt.yaml")
    assert [r.id for r in CR.load_rules(tmp_path)] == ["first-dirt-big-or-dirt-blood"]
    CR.set_enabled("first-dirt-big-or-dirt-blood", False, tmp_path)
    assert CR.load_rules(tmp_path) == []
    assert "# 補正ルールの見本" in (tmp_path / "first_dirt.yaml").read_text(encoding="utf-8")  # コメントは残る
    assert len(CR.load_rules(tmp_path, include_disabled=True)) == 1
    shutil.copy(EXAMPLE, tmp_path / "copy.yaml")
    with pytest.raises(CR.RuleError, match="重複"):
        CR.load_rules(tmp_path)
