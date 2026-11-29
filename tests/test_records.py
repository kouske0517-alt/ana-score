from pathlib import Path

from anascope.records import settle_ticket, summary
from anascope.sources.netkeiba_parse import parse_result

R = parse_result((Path(__file__).parent / "fixtures" / "result_202605050801.html").read_text(encoding="utf-8"))


def test_settle_each_kind():
    p = R["payouts"]
    assert settle_ticket("win", (8,), 100, p) == 140
    assert settle_ticket("place", (13,), 200, p) == 640
    assert settle_ticket("wide", (13, 5), 100, p) == 1420          # 順不同
    assert settle_ticket("umaren", (8, 5), 100, p) == 260
    assert settle_ticket("sanrenpuku", (13, 8, 5), 100, p) == 2300
    assert settle_ticket("sanrentan", (8, 5, 13), 100, p) == 4990
    assert settle_ticket("sanrentan", (5, 8, 13), 100, p) == 0      # 着順違い
    assert settle_ticket("win", (5,), 100, p) == 0


def test_summary_roi():
    recs = [{"stake": 1000, "payout": 2500, "hit": True, "verdict": "推奨"},
            {"stake": 3000, "payout": 0, "hit": False, "verdict": "勝負"},
            {"stake": 0, "payout": 0, "hit": False, "verdict": "見送り"}]
    s = summary(recs)
    assert s["roi"] == 0.625 and s["hit_rate"] == 0.5 and s["skipped"] == 1
    assert s["推奨"]["roi"] == 2.5
