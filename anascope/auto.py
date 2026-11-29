"""段階6：自動実行。GitHub Actions から定期的に呼ばれる。

  python -m anascope auto            … 発走前の対象レースを評価（発走の5〜30分前に1回）
  python -m anascope auto --settle   … その日の評価済みレースの結果を取り込む（同じレースは1回だけ）

対象レース・時間帯は config/rules.yaml の auto で決める。開催がない日は出馬表一覧を1回見て終わる。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta

from . import records
from .config import DATA_DIR, rules
from .models import now_jst
from .sources import netkeiba_fetch as nf
from .sources import netkeiba_parse as npz


def _post_dt(date: datetime, post_time: str) -> datetime:
    h, m = map(int, post_time.split(":"))
    return date.replace(hour=h, minute=m, second=0, microsecond=0)


def _evaluated_times(day: str, race_id: str) -> list[datetime]:
    out = []
    for f in (DATA_DIR / "evaluations" / day).glob(f"{race_id}_*.json"):
        out.append(datetime.fromisoformat(json.loads(f.read_text(encoding="utf-8"))["evaluated_at"]))
    return out


def due_races(races: list[dict], now: datetime, done: dict[str, list[datetime]], cfg: dict) -> list[dict]:
    """今評価すべきレース：対象のレース番号・競馬場で、発走まで min〜max 分、かつこの時間帯で未評価。"""
    lo, hi = cfg["window_minutes"]
    out = []
    for r in races:
        if r["race_no"] not in cfg["race_nos"] or (cfg.get("venues") and r["venue"] not in cfg["venues"]):
            continue
        post = _post_dt(now, r["post_time"])
        if not timedelta(minutes=lo) <= post - now <= timedelta(minutes=hi):
            continue
        if any(t >= post - timedelta(minutes=hi) for t in done.get(r["race_id"], [])):
            continue
        out.append(r)
    return out


def run(now: datetime | None = None, dry_run: bool = False, log=print) -> list[str]:
    """対象レースを評価して、保存したファイルのパスを返す。"""
    from .pipeline import evaluate_race
    from .report import render

    now = now or now_jst()
    cfg = rules()["auto"]
    day = now.strftime("%Y-%m-%d")
    races = npz.parse_race_list(nf.fetch_race_list(now.strftime("%Y%m%d")))
    if not races:
        log(f"{day}: 開催なし")
        return []
    done = {r["race_id"]: _evaluated_times(day, r["race_id"]) for r in races}
    due = due_races(races, now, done, cfg)
    log(f"{day} {now:%H:%M}: 開催 {len(races)}R / 評価対象 {len(due)}R")
    saved = []
    for r in due:
        label = f"{r['venue']}{r['race_no']}R {r['name']}（{r['post_time']}発走）"
        if dry_run:
            log(f"  評価する予定: {label}")
            continue
        try:
            res = evaluate_race(r["race_id"])
        except Exception as e:                      # 1レースの失敗で他を止めない
            log(f"  失敗: {label}: {type(e).__name__}: {e}")
            continue
        md = res["_path"].replace(".json", ".md")
        open(md, "w", encoding="utf-8").write(render(res))
        log(f"  {res['verdict']}: {label}")
        saved.append(res["_path"])
    return saved


def settle_day(day: str, log=print) -> list[dict]:
    """その日の評価済みレースのうち、まだ記録にないものの結果を取り込む。"""
    already = {r["race_id"] for r in records.load() if not r.get("backtest")}
    latest = {}
    for f in sorted((DATA_DIR / "evaluations" / day).glob("*.json")):
        latest[f.name.split("_")[0]] = f          # レースごとに最後の評価（発走前の最終判断）を採用
    out = []
    for rid, f in latest.items():
        if rid in already:
            continue
        ev = json.loads(f.read_text(encoding="utf-8"))
        res = npz.parse_result(nf.fetch_result(rid))
        if not res.get("available"):
            log(f"{rid}: 結果ページ未公開（後で再実行）")
            continue
        rec = records.settle(ev, res)
        records.append(rec)
        log(f"{rec['race']}: {rec['verdict']} 本命{rec['honmei']}→{rec['honmei_finish']}着 "
            f"勝ち馬{rec['winner']}({rec['winner_popularity']}人気) 賭け{rec['stake']}円 払戻{rec['payout']}円")
        out.append(rec)
    if not latest:
        log(f"{day}: 評価済みのレースなし")
    return out
