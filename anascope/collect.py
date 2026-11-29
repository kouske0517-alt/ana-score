"""手順1：データ収集。出馬表・馬柱・オッズ（時刻つき）を取り、品質ゲートにかけて保存する。"""
from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime

from .config import DATA_DIR
from .models import now_jst
from .quality import check_quality
from .sources import netkeiba_fetch as nf
from .sources import netkeiba_parse as npz


def collect_race(race_id: str, at: datetime | None = None) -> dict:
    sb_html, sb_at = nf.fetch_shutuba(race_id)
    card = npz.parse_shutuba(sb_html, race_id, sb_at)
    past_html, past_at = nf.fetch_past(race_id)
    past = {h.horse_id: h for h in npz.parse_shutuba_past(past_html)}
    jsons, o_at = nf.fetch_odds(race_id)
    odds = npz.parse_odds_api(jsons, o_at)

    # 過去走が0件の馬だけ全戦歴で「本当に初出走か」を確認する
    career = {}
    for e in card.entries:
        hp = past.get(e.horse_id)
        if hp is not None and not hp.runs:
            career[e.horse_id] = len(npz.parse_horse_results(nf.fetch_horse_results(e.horse_id)))

    at = at or now_jst()
    q = check_quality(card, past, odds, at, career)
    snap = {
        "race_id": race_id,
        "evaluated_at": at.isoformat(timespec="seconds"),
        "card": asdict(card),
        "past": {k: asdict(v) for k, v in past.items()},
        "odds": asdict(odds),
        "odds_label": odds.label(),
        "career_runs_checked": career,
        "quality": {"ok": q.ok, "blockers": q.blockers, "warnings": q.warnings},
        "fetched": {"shutuba": sb_at, "past": past_at, "odds": o_at},
    }
    out = DATA_DIR / "snapshots" / card.date / f"{race_id}_{nf.stamp()}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
    snap["_path"] = str(out)
    return snap


def collect_day(date: str, venues: list[str] | None = None, race_nos: list[int] | None = None) -> list[dict]:
    html, _ = nf.fetch_race_list(date)
    races = npz.parse_race_list(html)
    if venues:
        races = [r for r in races if r["venue"] in venues]
    if race_nos:
        races = [r for r in races if r["race_no"] in race_nos]
    return [dict(meta=r, snap=collect_race(r["race_id"])) for r in races]
