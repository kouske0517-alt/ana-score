"""手順5：トラックバイアス。当日（このレースより前）と前週の同じ競馬場・同じ芝ダの結果から、
3着以内馬の「馬番の内外」と「4角位置の前後」の偏りを測る。

in_out:  負=内有利 / 正=外有利（-0.5〜+0.5, 0が偏りなし）
front_back: 負=前有利 / 正=後ろ有利
"""
from __future__ import annotations

import statistics

from .sources import netkeiba_fetch as nf
from .sources import netkeiba_parse as npz


def _same_meeting_days(race_id: str, back_days: int = 3) -> list[tuple[str, int]]:
    """race_id: yyyy vv kk dd rr。同開催の今日と、その前 back_days 日ぶんの (日のプレフィックス, 最大R)"""
    head, day, rno = race_id[:8], int(race_id[8:10]), int(race_id[10:12])
    out = [(f"{head}{day:02d}", rno - 1)]
    for d in range(day - 1, max(day - back_days, 0) - 1, -1):
        if d >= 1:
            out.append((f"{head}{d:02d}", 12))
    return out


def collect_bias_samples(race_id: str, surface: str, back_days: int = 3) -> list[dict]:
    samples = []
    for prefix, max_r in _same_meeting_days(race_id, back_days):
        for r in range(1, max_r + 1):
            rid = f"{prefix}{r:02d}"
            try:
                res = npz.parse_result(nf.fetch_result(rid))
            except Exception:
                continue
            if not res.get("available") or res["meta"]["surface"] != surface:
                continue
            rows = [x for x in res["rows"] if x["finish"]]
            n = len(rows)
            if n < 5:
                continue
            for x in rows:
                if x["finish"] > 3:
                    continue
                samples.append({
                    "race_id": rid, "today": prefix == race_id[:10],
                    "in_out": (x["umaban"] - 1) / (n - 1) - 0.5 if x["umaban"] else None,
                    "front_back": (x["corner4_pos"] - 1) / (n - 1) - 0.5 if x.get("corner4_pos") else None,
                })
    return samples


def summarize_bias(samples: list[dict], today_weight: float = 2.0, threshold: float = 0.08) -> dict:
    def wmean(key):
        vals = [(s[key], today_weight if s["today"] else 1.0) for s in samples if s[key] is not None]
        if not vals:
            return None
        return sum(v * w for v, w in vals) / sum(w for _, w in vals)
    io, fb = wmean("in_out"), wmean("front_back")
    races = len({s["race_id"] for s in samples})
    label = lambda v, neg, pos: "判定不能" if v is None else (neg if v < -threshold else pos if v > threshold else "フラット")
    return {
        "races": races, "top3_horses": len(samples),
        "in_out": None if io is None else round(io, 3), "front_back": None if fb is None else round(fb, 3),
        "in_out_label": label(io, "内有利", "外有利"), "front_back_label": label(fb, "前有利", "差し有利"),
        "reliable": races >= 4,
    }


def track_bias(race_id: str, surface: str) -> dict:
    return summarize_bias(collect_bias_samples(race_id, surface))
