"""netkeiba からの取得。間隔を空け、取得物は生データのまま data/raw に保存する。

- オッズ・出馬表は時刻つきで毎回保存（上書きしない）
- 確定済みの過去レース結果・血統は一度取れば再取得しない（キャッシュ）
"""
from __future__ import annotations

import re
import time
from pathlib import Path

import requests

from ..config import DATA_DIR, rules
from ..models import now_jst

_last = 0.0
RAW = DATA_DIR / "raw"
ODDS_TYPES = {1: "win", 2: "place", 4: "umaren", 5: "wide", 7: "sanrenpuku", 8: "sanrentan"}


def _get(url: str) -> str:
    global _last
    cfg = rules()["fetch"]
    wait = cfg["min_interval_sec"] - (time.time() - _last)
    if wait > 0:
        time.sleep(wait)
    for attempt in range(4):
        r = requests.get(url, headers={"User-Agent": cfg["user_agent"]}, timeout=30)
        _last = time.time()
        # netkeiba は連続アクセスで不定期に 400/429/5xx を返すので、間隔を広げて再試行
        if r.status_code in (400, 429) or r.status_code >= 500:
            time.sleep(3 * (attempt + 1))
            continue
        break
    r.raise_for_status()
    return decode(r.content, r.headers.get("Content-Type", ""))


_CHARSET = re.compile(rb"""charset\s*=\s*["']?([A-Za-z0-9_\-]+)""", re.I)


def decode(content: bytes, content_type: str = "") -> str:
    """ページが宣言した文字コードで読む。

    推測（requests の apparent_encoding）は短いページで UTF-8 を Mac Roman と取り違え、
    馬名・父名が「„Éę„Éľ…」のように化けたので使わない。
    宣言の優先順：<meta charset> → HTTP ヘッダ → UTF-8 → EUC-JP → CP932（読めたものを採用）。
    """
    declared = [m.group(1).decode("ascii") for m in [_CHARSET.search(content[:4096])] if m]
    declared += [m.group(1).decode("ascii") for m in [_CHARSET.search(content_type.encode("latin-1", "ignore"))] if m]
    for enc in declared + ["utf-8", "euc-jp", "cp932"]:
        try:
            return content.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return content.decode("utf-8", errors="replace")


def _save(rel: str, text: str) -> Path:
    p = RAW / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def stamp() -> str:
    return now_jst().strftime("%Y%m%dT%H%M%S")


def now_iso() -> str:
    return now_jst().isoformat(timespec="seconds")


def cached(url: str, rel_prefix: str, max_age_hours: float | None, valid=lambda t: True) -> str:
    """rel_prefix_*.html の最新が max_age_hours 以内（None=無期限）かつ valid ならそれを返す。"""
    p = RAW / rel_prefix
    files = sorted(p.parent.glob(p.name + "_*")) if p.parent.exists() else []
    if files:
        latest = files[-1]
        fresh = max_age_hours is None or time.time() - latest.stat().st_mtime < max_age_hours * 3600
        text = latest.read_text(encoding="utf-8")
        if fresh and valid(text):
            return text
    text = _get(url)
    ext = ".json" if "api_get" in url else ".html"
    _save(f"{rel_prefix}_{stamp()}{ext}", text)
    return text


# ---------------------------------------------------------------- 当日系（毎回取得）
def fetch_race_list(date: str, past_ok: bool = False) -> str:
    """date: YYYYMMDD。past_ok=True なら過去日のキャッシュを無期限に使う。"""
    url = f"https://race.netkeiba.com/top/race_list_sub.html?kaisai_date={date}"
    return cached(url, f"lists/{date}/race_list", None if past_ok else 0, lambda t: "RaceList" in t or past_ok)


def fetch_shutuba(race_id: str) -> tuple[str, str]:
    html = _get(f"https://race.netkeiba.com/race/shutuba.html?race_id={race_id}")
    _save(f"races/{race_id}/shutuba_{stamp()}.html", html)
    return html, now_iso()


def fetch_past(race_id: str, max_age_hours: float = 0) -> tuple[str, str]:
    url = f"https://race.netkeiba.com/race/shutuba_past.html?race_id={race_id}"
    return cached(url, f"races/{race_id}/past", max_age_hours), now_iso()


def fetch_odds(race_id: str, types: tuple[int, ...] = (1, 2)) -> tuple[dict[str, str], str]:
    """{種類名: json文字列}, 取得時刻"""
    base = "https://race.netkeiba.com/api/api_get_jra_odds.html?race_id={}&type={}&action=update"
    st, out = stamp(), {}
    for t in types:
        txt = _get(base.format(race_id, t))
        _save(f"races/{race_id}/odds_{ODDS_TYPES[t]}_{st}.json", txt)
        out[ODDS_TYPES[t]] = txt
    return out, now_iso()


# ---------------------------------------------------------------- キャッシュ系
def fetch_horse_results(horse_id: str, max_age_hours: float = 72) -> str:
    return cached(f"https://db.netkeiba.com/horse/result/{horse_id}/", f"horses/{horse_id}", max_age_hours)


def fetch_ped(horse_id: str) -> str:
    return cached(f"https://db.netkeiba.com/horse/ped/{horse_id}/", f"ped/{horse_id}", None,
                  lambda t: "blood_table" in t)


def fetch_sire(sire_id: str, max_age_hours: float = 24 * 30) -> str:
    return cached(f"https://db.netkeiba.com/horse/sire/{sire_id}/", f"sire/{sire_id}", max_age_hours)


def fetch_result(race_id: str, final: bool = True) -> str:
    """結果ページ。公開が遅れることがあるので、結果表が無いものはキャッシュしない。"""
    url = f"https://race.netkeiba.com/race/result.html?race_id={race_id}"
    return cached(url, f"results/{race_id}/result", None if final else 0,
                  lambda t: "RaceTable01" in t and "Payout_Detail_Table" in t)
