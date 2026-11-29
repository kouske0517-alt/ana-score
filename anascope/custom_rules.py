"""段階7：後から追加する補正ルール（config/custom_rules/*.yaml）。

1ファイル1ルール。条件（when）に合う馬の能力評価を補正（effect）する。
  - enabled: false で止められる（ファイルは消さない）
  - source（動画URL・振り返りレースID）は必須
  - 能力評価はオッズを使わない決まりなので、人気・オッズを条件にしたルールは読み込み時にエラーにする
  - 名前が _ で始まるファイル（_example.yaml など）は見本として読み飛ばす

書き方は config/custom_rules/_example.yaml を参照。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml

from .config import CONFIG_DIR

RULES_DIR = CONFIG_DIR / "custom_rules"
COMPONENTS = ("form", "course", "frame", "blood", "bias", "pace")
FORBIDDEN = {"odds", "win_odds", "popularity", "ninki", "人気", "オッズ"}

# 条件に使える項目 → (説明, 判定関数(馬の事実, 値) -> bool)
_num = lambda k, op: (lambda f, v: f.get(k) is not None and op(f[k], v))
CONDITIONS = {
    "surface":                ("芝 / ダ", lambda f, v: f["surface"] in _list(v)),
    "venue":                  ("競馬場（例: 東京、[東京, 中山]）", lambda f, v: f["venue"] in _list(v)),
    "distance_min":           ("距離がこれ以上（m）", _num("distance", lambda a, b: a >= b)),
    "distance_max":           ("距離がこれ以下（m）", _num("distance", lambda a, b: a <= b)),
    "class_level_min":        ("クラスがこれ以上（2=新馬・未勝利 3=1勝 4=2勝 5=3勝 6=OP・L 7=G3 8=G2 9=G1）",
                               _num("class_level", lambda a, b: a >= b)),
    "class_level_max":        ("クラスがこれ以下", _num("class_level", lambda a, b: a <= b)),
    "first_surface":          ("今回が初めての芝/ダ（全戦歴で確認）", lambda f, v: f["first_surface"] == bool(v)),
    "career_runs_max":        ("通算出走数がこれ以下", _num("career_runs", lambda a, b: a <= b)),
    "body_weight_min":        ("馬体重がこれ以上（kg。発表前は不一致扱い）", _num("body_weight", lambda a, b: a >= b)),
    "body_weight_max":        ("馬体重がこれ以下（kg）", _num("body_weight", lambda a, b: a <= b)),
    "sex":                    ("牡 / 牝 / セ", lambda f, v: f["sex"] in _list(v)),
    "age_min":                ("年齢がこれ以上", _num("age", lambda a, b: a >= b)),
    "age_max":                ("年齢がこれ以下", _num("age", lambda a, b: a <= b)),
    "sire":                   ("父の名前", lambda f, v: f["sire"] in _list(v)),
    "broodmare_sire":         ("母父の名前", lambda f, v: f["broodmare_sire"] in _list(v)),
    "sire_turf_win_rate_min": ("父の産駒の芝勝率がこれ以上（0.1=10%）", _num("sire_turf_win_rate", lambda a, b: a >= b)),
    "sire_dirt_win_rate_min": ("父の産駒のダ勝率がこれ以上", _num("sire_dirt_win_rate", lambda a, b: a >= b)),
    "style":                  ("脚質（逃げ / 先行 / 差し / 追込）", lambda f, v: f["style"] in _list(v)),
    "waku_min":               ("枠番がこれ以上", _num("waku", lambda a, b: a >= b)),
    "waku_max":               ("枠番がこれ以下", _num("waku", lambda a, b: a <= b)),
}


def _list(v) -> list:
    return v if isinstance(v, list) else [v]


class RuleError(ValueError):
    pass


@dataclass
class Rule:
    id: str
    title: str
    enabled: bool
    source: list[str]
    when: dict
    effect: dict
    added: str = ""
    path: str = ""
    notes: list[str] = field(default_factory=list)

    def matches(self, facts: dict) -> bool:
        return _match(self.when, facts)

    def describe_effect(self) -> str:
        out = []
        if "score_add" in self.effect:
            out.append(f"能力スコア{self.effect['score_add']:+g}")
        for k, v in (self.effect.get("component_min") or {}).items():
            out.append(f"{k}を最低{v}")
        for k, v in (self.effect.get("component_add") or {}).items():
            out.append(f"{k}{v:+g}")
        return "・".join(out)


def _match(when: dict, facts: dict) -> bool:
    for k, v in when.items():
        if k == "any":
            if not any(_match(sub, facts) for sub in v):
                return False
        elif not CONDITIONS[k][1](facts, v):
            return False
    return True


def _check_when(when: Any, where: str) -> None:
    if not isinstance(when, dict) or not when:
        raise RuleError(f"{where}: when（条件）が空です")
    for k, v in when.items():
        if k.lower() in FORBIDDEN or any(x in k for x in ("odds", "popular")):
            raise RuleError(f"{where}: 「{k}」は使えません。能力評価はオッズ・人気を使わない決まりです（仕様書1章）")
        if k == "any":
            if not isinstance(v, list) or not v:
                raise RuleError(f"{where}: any は条件のリストで書いてください")
            for i, sub in enumerate(v):
                _check_when(sub, f"{where} any[{i}]")
        elif k not in CONDITIONS:
            raise RuleError(f"{where}: 条件「{k}」はありません。使えるもの: {', '.join(CONDITIONS)}, any")


def _check_effect(effect: Any, where: str) -> None:
    if not isinstance(effect, dict) or not effect:
        raise RuleError(f"{where}: effect（補正）が空です")
    for k, v in effect.items():
        if k == "score_add":
            if not isinstance(v, (int, float)) or abs(v) > 15:
                raise RuleError(f"{where}: score_add は -15〜+15 の数にしてください")
        elif k in ("component_min", "component_add"):
            if not isinstance(v, dict):
                raise RuleError(f"{where}: {k} は {{要素: 値}} で書いてください")
            for c, x in v.items():
                if c not in COMPONENTS:
                    raise RuleError(f"{where}: 要素「{c}」はありません。使えるもの: {', '.join(COMPONENTS)}")
                if not isinstance(x, (int, float)) or not (-1 <= x <= 1):
                    raise RuleError(f"{where}: {k}.{c} は -1〜1 の数にしてください")
        else:
            raise RuleError(f"{where}: 補正「{k}」はありません。使えるもの: score_add, component_min, component_add")


def parse_rule(data: dict, path: str = "") -> Rule:
    where = Path(path).name or "ルール"
    if not isinstance(data, dict):
        raise RuleError(f"{where}: YAML の形が正しくありません")
    for k in ("id", "title", "source", "when", "effect"):
        if not data.get(k):
            raise RuleError(f"{where}: {k} がありません" + ("（動画URLや振り返りレースIDを必ず書く）" if k == "source" else ""))
    _check_when(data["when"], where)
    _check_effect(data["effect"], where)
    return Rule(id=str(data["id"]), title=str(data["title"]), enabled=bool(data.get("enabled", True)),
                source=[str(s) for s in _list(data["source"])], when=data["when"], effect=data["effect"],
                added=str(data.get("added", "")), path=path)


def load_rules(folder: Path = RULES_DIR, include_disabled: bool = False) -> list[Rule]:
    rules, seen = [], {}
    for p in sorted(folder.glob("*.y*ml")) if folder.exists() else []:
        if p.name.startswith("_"):
            continue
        r = parse_rule(yaml.safe_load(p.read_text(encoding="utf-8")), str(p))
        if r.id in seen:
            raise RuleError(f"{p.name}: id「{r.id}」が {Path(seen[r.id]).name} と重複しています")
        seen[r.id] = str(p)
        if r.enabled or include_disabled:
            rules.append(r)
    return rules


def set_enabled(rule_id: str, on: bool, folder: Path = RULES_DIR) -> Path:
    """enabled の行だけ書き換える（コメントや並びは残す）。"""
    for r in load_rules(folder, include_disabled=True):
        if r.id == rule_id:
            p = Path(r.path)
            text = p.read_text(encoding="utf-8")
            line = f"enabled: {'true' if on else 'false'}"
            new, n = re.subn(r"(?m)^enabled:.*$", line, text, count=1)
            p.write_text(new if n else f"{line}\n{text}", encoding="utf-8")
            return p
    raise RuleError(f"id「{rule_id}」のルールがありません")


# ---- 評価への適用 -------------------------------------------------------------

def _int(s) -> Optional[int]:
    m = re.match(r"\s*(\d+)", str(s or ""))
    return int(m.group(1)) if m else None


def horse_facts(*, card, entry, flags: dict, career_runs: Optional[int], sire_stats: dict, ped: dict,
                style: str, class_level: Optional[int]) -> dict:
    """ルールの条件判定に使う事実。オッズ・人気は入れない。"""
    ts, tw = sire_stats.get("turf_starts") or 0, sire_stats.get("turf_wins") or 0
    ds, dw = sire_stats.get("dirt_starts") or 0, sire_stats.get("dirt_wins") or 0
    m = re.match(r"(牡|牝|セ)(\d+)", entry.sex_age or "")
    return {
        "surface": card.surface, "venue": card.venue, "distance": card.distance, "class_level": class_level,
        "first_surface": bool(flags.get("first_surface")), "career_runs": career_runs,
        "body_weight": _int(entry.body_weight), "sex": m.group(1) if m else None,
        "age": int(m.group(2)) if m else None, "sire": ped.get("sire", ""), "broodmare_sire": ped.get("bms", ""),
        "sire_turf_win_rate": tw / ts if ts else None, "sire_dirt_win_rate": dw / ds if ds else None,
        "style": style, "waku": entry.waku,
    }


def apply(rules: list[Rule], facts: dict, comps: dict, neutral: float) -> tuple[dict, float, list[str]]:
    """合うルールの補正をかける。戻り値：(補正後の要素, 能力スコアへの加点, 適用したルールの説明)。"""
    comps = dict(comps)
    add, applied = 0.0, []
    for r in rules:
        if not r.matches(facts):
            continue
        for k, v in (r.effect.get("component_min") or {}).items():
            comps[k] = max(neutral if comps[k] is None else comps[k], v)
        for k, v in (r.effect.get("component_add") or {}).items():
            comps[k] = max(0.0, min(1.0, (neutral if comps[k] is None else comps[k]) + v))
        add += r.effect.get("score_add", 0)
        applied.append(f"{r.title}（{r.describe_effect()}）")
    return comps, add, applied
