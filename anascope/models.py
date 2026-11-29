from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Literal, Optional

OddsKind = Literal["live", "final", "forecast", "none"]


@dataclass
class Entry:
    horse_id: str
    name: str
    waku: Optional[int]          # 枠順確定前は None
    umaban: Optional[int]        # 枠順確定前は None
    sex_age: str
    weight_carried: Optional[float]
    jockey: str
    trainer: str
    body_weight: str = ""        # 例 "488(+6)"。発表前は空
    scratched: bool = False


@dataclass
class PastRun:
    date: str                    # YYYY-MM-DD
    venue: str                   # 例 "京都"
    race_name: str
    grade: str
    surface: str                 # 芝 / ダ / 障
    distance: Optional[int]
    course_note: str             # 例 "外"
    going: str                   # 良 稍 重 不
    field_size: Optional[int]
    umaban: Optional[int]
    popularity: Optional[int]
    finish: Optional[int]        # 中止・除外などは None
    finish_raw: str
    jockey: str
    weight_carried: Optional[float]
    passing: str                 # 例 "14-14-15-17"
    last3f: Optional[float]
    body_weight: str
    winner_or_second: str
    margin_raw: str              # "(0.3)" など
    margin_sec: Optional[float]
    margin_ambiguous: bool       # 着差0.0で着順も不明なとき True


@dataclass
class HorsePast:
    horse_id: str
    name: str
    sire: str
    dam: str
    broodmare_sire: str
    runs: list[PastRun] = field(default_factory=list)


@dataclass
class OddsSnapshot:
    kind: OddsKind
    status_raw: str              # netkeiba API の status
    official_at: Optional[str]   # 公式（JRA）発表時刻 "YYYY-MM-DD HH:MM:SS"
    fetched_at: str              # こちらの取得時刻（JST, ISO）
    win: dict[int, Optional[float]] = field(default_factory=dict)        # 馬番 → 単勝
    popularity: dict[int, Optional[int]] = field(default_factory=dict)
    place: dict[int, tuple[Optional[float], Optional[float]]] = field(default_factory=dict)
    combos: dict[str, dict[tuple, float]] = field(default_factory=dict)   # umaren/wide/sanrenpuku/sanrentan

    def label(self) -> str:
        names = {"live": "発売中オッズ", "final": "確定オッズ", "forecast": "予想オッズ", "none": "オッズなし"}
        return f"{names[self.kind]}（公式 {self.official_at or '不明'} / 取得 {self.fetched_at}）"


@dataclass
class RaceCard:
    race_id: str
    date: str                    # YYYY-MM-DD
    venue: str
    race_no: int
    name: str
    post_time: str               # "15:40"
    surface: str
    distance: Optional[int]
    direction: str               # 左 / 右 / 直
    course_note: str             # 例 "C" "外"
    going: str
    weather: str
    class_text: str
    field_size: Optional[int]
    entries: list[Entry] = field(default_factory=list)
    fetched_at: str = ""

    @property
    def waku_fixed(self) -> bool:
        active = [e for e in self.entries if not e.scratched]
        return bool(active) and all(e.umaban is not None for e in active)


def to_dict(obj) -> dict:
    return asdict(obj)


def now_jst() -> datetime:
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo("Asia/Tokyo"))
