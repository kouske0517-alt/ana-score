"""クラスの序列（数値が大きいほど上）。不明は None（推測で埋めない）。"""
from __future__ import annotations

import re
from typing import Optional

JRA_VENUES = {"札幌", "函館", "福島", "新潟", "東京", "中山", "中京", "京都", "阪神", "小倉"}

_GRADE = {"GI": 9, "G1": 9, "JpnI": 9, "GII": 8, "G2": 8, "JpnII": 8, "GIII": 7, "G3": 7, "JpnIII": 7,
          "L": 6, "OP": 6, "3勝": 5, "2勝": 4, "1勝": 3}


def level_from_grade_or_name(grade: str, race_name: str) -> Optional[int]:
    g = (grade or "").replace("Ｇ", "G")
    if g in _GRADE:
        return _GRADE[g]
    n = race_name or ""
    for pat, lv in ((r"新馬", 2), (r"未勝利", 2), (r"1勝クラス|500万", 3), (r"2勝クラス|1000万", 4),
                    (r"3勝クラス|1600万", 5), (r"オープン", 6)):
        if re.search(pat, n):
            return lv
    return None


def today_level(name: str, class_text: str) -> Optional[int]:
    m = re.search(r"\((G[123])\)", name)
    if m:
        return _GRADE[m.group(1)]
    return level_from_grade_or_name("", class_text)


def is_jra(venue: str) -> bool:
    return venue in JRA_VENUES
