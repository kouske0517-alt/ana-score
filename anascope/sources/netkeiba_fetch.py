"""netkeiba からの取得。間隔を空け、取得物は生データのまま data/raw に保存する。

オッズは時刻つきで毎回保存（上書きしない）。出馬表・馬柱・戦歴も取得時刻つきで保存する。
"""
from __future__ import annotations

import time
from pathlib import Path

import requests

from ..config import DATA_DIR, rules
from ..models import now_jst

_last = 0.0


def _get(url: str) -> str:
    global _last
    cfg = rules()["fetch"]
    wait = cfg["min_interval_sec"] - (time.time() - _last)
    if wait > 0:
        time.sleep(wait)
    r = requests.get(url, headers={"User-Agent": cfg["user_agent"]}, timeout=30)
    _last = time.time()
    r.raise_for_status()
    r.encoding = r.apparent_encoding if "db.netkeiba" in url else "utf-8"
    return r.text


def _save(rel: str, text: str) -> Path:
    p = DATA_DIR / "raw" / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def stamp() -> str:
    return now_jst().strftime("%Y%m%dT%H%M%S")


def fetch_race_list(date: str) -> tuple[str, str]:
    """date: YYYYMMDD"""
    html = _get(f"https://race.netkeiba.com/top/race_list_sub.html?kaisai_date={date}")
    _save(f"{date}/race_list_{stamp()}.html", html)
    return html, now_jst().isoformat(timespec="seconds")


def fetch_shutuba(race_id: str) -> tuple[str, str]:
    html = _get(f"https://race.netkeiba.com/race/shutuba.html?race_id={race_id}")
    _save(f"races/{race_id}/shutuba_{stamp()}.html", html)
    return html, now_jst().isoformat(timespec="seconds")


def fetch_past(race_id: str) -> tuple[str, str]:
    html = _get(f"https://race.netkeiba.com/race/shutuba_past.html?race_id={race_id}")
    _save(f"races/{race_id}/past_{stamp()}.html", html)
    return html, now_jst().isoformat(timespec="seconds")


def fetch_odds(race_id: str) -> tuple[str, str, str]:
    """(単勝json, 複勝json, 取得時刻)"""
    base = f"https://race.netkeiba.com/api/api_get_jra_odds.html?race_id={race_id}&action=update&type="
    w = _get(base + "1")
    p = _get(base + "2")
    st = stamp()
    _save(f"races/{race_id}/odds_win_{st}.json", w)
    _save(f"races/{race_id}/odds_place_{st}.json", p)
    return w, p, now_jst().isoformat(timespec="seconds")


def fetch_horse_results(horse_id: str, max_age_hours: float = 72) -> str:
    """全戦歴。週内はキャッシュを使う（同じ馬を何度も取りに行かない）。"""
    d = DATA_DIR / "raw" / "horses"
    cached = sorted(d.glob(f"{horse_id}_*.html")) if d.exists() else []
    if cached and time.time() - cached[-1].stat().st_mtime < max_age_hours * 3600:
        return cached[-1].read_text(encoding="utf-8")
    html = _get(f"https://db.netkeiba.com/horse/result/{horse_id}/")
    _save(f"horses/{horse_id}_{stamp()}.html", html)
    return html


def fetch_result(race_id: str) -> tuple[str, str]:
    html = _get(f"https://race.netkeiba.com/race/result.html?race_id={race_id}")
    _save(f"races/{race_id}/result_{stamp()}.html", html)
    return html, now_jst().isoformat(timespec="seconds")
