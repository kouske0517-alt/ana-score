from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from anascope.auto import due_races

JST = ZoneInfo("Asia/Tokyo")
CFG = {"race_nos": [11, 12], "venues": [], "window_minutes": [5, 30]}
RACES = [
    {"race_id": "A11", "venue": "東京", "race_no": 11, "name": "x", "post_time": "15:00"},
    {"race_id": "A12", "venue": "東京", "race_no": 12, "name": "x", "post_time": "15:40"},
    {"race_id": "A10", "venue": "東京", "race_no": 10, "name": "x", "post_time": "14:45"},
    {"race_id": "B11", "venue": "京都", "race_no": 11, "name": "x", "post_time": "15:05"},
]


def at(hm):
    h, m = map(int, hm.split(":"))
    return datetime(2026, 11, 29, h, m, tzinfo=JST)


def ids(now, done=None, cfg=CFG):
    return [r["race_id"] for r in due_races(RACES, now, done or {}, cfg)]


def test_only_target_races_inside_window():
    assert ids(at("14:35")) == ["A11", "B11"]      # 10Rは対象外、12Rはまだ65分前
    assert ids(at("14:20")) == []                  # 40分前は早すぎる
    assert ids(at("14:57")) == ["B11"]             # 東京11Rは3分前で遅すぎ、京都11Rは8分前で対象
    assert ids(at("15:01")) == []                  # 京都11Rも4分前で遅すぎ


def test_evaluated_once_per_window():
    done = {"A11": [at("14:31")]}
    assert ids(at("14:45"), done) == ["B11"]
    # 朝の評価（ウィンドウより前）は数えない
    assert ids(at("14:45"), {"A11": [at("11:00")]}) == ["A11", "B11"]


def test_venue_filter():
    assert ids(at("14:35"), cfg=CFG | {"venues": ["京都"]}) == ["B11"]
