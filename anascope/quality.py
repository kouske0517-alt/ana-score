"""データ品質ゲート。blockers が1つでもあれば、そのレースは「見送り」（少額提案もしない）。"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Mapping, Optional
from zoneinfo import ZoneInfo

from .config import rules
from .models import HorsePast, OddsSnapshot, RaceCard

JST = ZoneInfo("Asia/Tokyo")


@dataclass
class QualityReport:
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.blockers


def check_quality(card: RaceCard, past: Mapping[str, HorsePast], odds: Optional[OddsSnapshot],
                  at: datetime, career_runs: Mapping[str, int] | None = None) -> QualityReport:
    cfg = rules()["quality"]
    q = QualityReport()
    active = [e for e in card.entries if not e.scratched]
    career_runs = career_runs or {}

    if not active:
        q.blockers.append("出馬表が取得できていない")
        return q

    if not card.waku_fixed:
        q.blockers.append("枠順が未確定（馬番なし。確定前は50音順のため馬番と対応しない）")

    # オッズ
    if odds is None or odds.kind == "none":
        q.blockers.append("オッズが取得できていない")
    elif odds.kind == "forecast":
        q.blockers.append(f"予想オッズしかない（本番の発売オッズではない）: {odds.label()}")
    else:
        if not odds.official_at:
            q.blockers.append("オッズの公式発表時刻が不明")
        else:
            off = datetime.strptime(odds.official_at, "%Y-%m-%d %H:%M:%S").replace(tzinfo=JST)
            age = (at - off).total_seconds() / 60
            if age > cfg["max_odds_age_minutes"]:
                q.blockers.append(f"オッズが古い（{age:.0f}分前のもの / 上限{cfg['max_odds_age_minutes']}分）: {odds.label()}")
        if card.waku_fixed:
            want = {e.umaban for e in active}
            scratched = {e.umaban for e in card.entries if e.scratched}
            # 取消・除外馬はオッズAPIに 999.9 などで残るので除いて比較する
            have = {u for u, v in odds.win.items() if v is not None and u not in scratched}
            if want != have:
                q.blockers.append(f"出馬表とオッズの馬番が一致しない（出馬表のみ:{sorted(want - have)} オッズのみ:{sorted(have - want)}）")

    # 馬柱
    for e in active:
        hp = past.get(e.horse_id)
        if hp is None:
            q.blockers.append(f"{e.name}: 馬柱が取得できていない")
            continue
        if hp.name != e.name:
            q.blockers.append(f"{e.name}: 馬柱の馬名が「{hp.name}」になっている（馬名と父の列の入れ替わりの疑い）")
        if not hp.runs:
            if career_runs.get(e.horse_id) == 0:
                q.warnings.append(f"{e.name}: 初出走（全戦歴で確認済み）")
            else:
                q.blockers.append(f"{e.name}: 過去走が取れていない（初出走かどうか全戦歴で未確認）")
        for r in hp.runs:
            if r.finish is None and r.finish_raw:
                q.warnings.append(f"{e.name}: {r.date} {r.race_name} は「{r.finish_raw}」（着順なし・能力評価に使わない）")
            elif r.margin_ambiguous:
                q.warnings.append(f"{e.name}: {r.date} {r.race_name} の着差0.0は勝ち負けが判別できない")
    return q
