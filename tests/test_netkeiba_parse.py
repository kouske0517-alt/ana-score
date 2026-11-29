from pathlib import Path

from anascope.sources.netkeiba_parse import (
    corner_positions,
    parse_horse_results,
    parse_odds_api,
    parse_race_list,
    parse_result,
    parse_shutuba,
    parse_shutuba_past,
)

F = Path(__file__).parent / "fixtures"


def read(name):
    return (F / name).read_text(encoding="utf-8")


def test_race_list():
    races = parse_race_list(read("race_list_20261129.html"))
    assert len(races) == 24
    jc = next(r for r in races if r["race_id"] == "202605050812")
    assert (jc["venue"], jc["surface"], jc["distance"], jc["field_size"]) == ("東京", "芝", 2400, 18)


def test_shutuba():
    c = parse_shutuba(read("shutuba_202605050812.html"), "202605050812", "t")
    assert c.name.startswith("ジャパンC") and c.distance == 2400 and c.direction == "左"
    assert len(c.entries) == 18 and c.waku_fixed
    assert [e.umaban for e in c.entries] == list(range(1, 19))
    assert c.entries[0].name == "ヘデントール" and c.entries[0].horse_id == "2021105521"


def test_past_identifies_horse_by_link_not_column():
    past = parse_shutuba_past(read("past_202605050812.html"))
    assert len(past) == 18
    h = past[0]
    assert (h.name, h.sire, h.broodmare_sire) == ("ヘデントール", "ルーラーシップ", "ステイゴールド")
    r = h.runs[0]
    assert (r.date, r.surface, r.distance, r.finish, r.popularity, r.passing) == ("2026-10-04", "芝", 2400, 5, 5, "14-14-15-17")


def test_past_swapped_columns_are_repaired():
    # netkeiba の癖: 父の列に馬名(リンク)、馬名の列に父が入る
    html = read("past_202605050812.html").replace(
        '<div class="Horse01 fc">ルーラーシップ</div>\n<div class="Horse02">\n'
        '<a href="https://db.netkeiba.com/horse/2021105521" target="_blank"> ヘデントール</a>\n</div>',
        '<div class="Horse01 fc"><a href="https://db.netkeiba.com/horse/2021105521" target="_blank">ヘデントール</a></div>\n'
        '<div class="Horse02">ルーラーシップ</div>', 1)
    assert "Horse02\">ルーラーシップ" in html
    h = parse_shutuba_past(html)[0]
    assert (h.horse_id, h.name, h.sire) == ("2021105521", "ヘデントール", "ルーラーシップ")


def test_horse_results_full_history():
    rows = parse_horse_results(read("horse_result_2021105521.html"))
    assert len(rows) == 12
    assert rows[-1]["race_name"] == "2歳新馬" and rows[-1]["surface"] == "芝"


def test_odds_api_keeps_kind_and_time():
    names = {1: "win", 2: "place", 4: "umaren", 5: "wide", 7: "sanrenpuku", 8: "sanrentan"}
    o = parse_odds_api({v: read(f"odds{k}_202605050812.json") for k, v in names.items()}, "2026-11-29T11:04:20+09:00")
    assert len(o.combos["sanrentan"]) == 4896 and o.combos["wide"][(1, 2)] > 0
    assert o.kind == "live" and o.official_at.startswith("2026-11-29 11:")
    assert len(o.win) == 18 and o.place[1][0] <= o.place[1][1]
    assert "発売中オッズ" in o.label()


def test_result_payouts_and_corners():
    r = parse_result(read("result_202605050801.html"))
    assert r["rows"][0]["umaban"] == 8 and r["rows"][0]["finish"] == 1
    assert r["payouts"]["Fuku3"] == [{"numbers": [5, 8, 13], "yen": 2300}]
    assert len(r["payouts"]["Wide"]) == 3
    assert r["rows"][0]["corner4_pos"] == 4


def test_corner_positions():
    assert corner_positions("1(12,13)2,8") == {1: 1, 12: 2, 13: 2, 2: 4, 8: 5}
