"""予想手順 1〜8 を必ずこの順で実行する。印（本命）は手順8で、手順7の数値からのみ決まる。"""
from __future__ import annotations

import json
import math
from dataclasses import asdict
from datetime import datetime

from . import bets as B
from . import custom_rules as CR
from .ana_score import AnaInputs, ana_score
from .bias import track_bias
from .classes import today_level
from .config import DATA_DIR, rules
from .horse_eval import (bias_fit, blood_score, course_aptitude, form_score, frame_score, has_recent_top,
                         overseas_share, winless)
from .models import now_jst
from .pace import judge_pace, running_style, style_fit
from .probability import (apply_longshot_cap, blend_with_market, blended_buy_line, buy_line, expected_value,
                          place_probs, win_probs_from_scores)
from .quality import check_quality
from .sources import netkeiba_fetch as nf
from .sources import netkeiba_parse as npz
from .trends import race_trends

COMPONENTS = ("form", "course", "frame", "blood", "bias", "pace")
JP = {"form": "近走", "course": "コース適性", "frame": "枠", "blood": "血統", "bias": "バイアス", "pace": "展開"}


def _clip(x):
    return max(0.0, min(1.0, x))


def upset_index(trends, n_runners, fav_odds) -> tuple[float, list[str]]:
    parts, notes = [], []
    if trends and trends.get("editions", 0) >= 5:
        w, n = trends["fav_win"]
        if n:
            parts.append(_clip((0.45 - w / n) / 0.35))
            notes.append(f"過去{n}回の1番人気 {w}勝")
        if trends.get("trio_median_yen"):
            parts.append(_clip((math.log10(trends["trio_median_yen"]) - 3.3) / 1.4))
            notes.append(f"3連複配当の中央値 {int(trends['trio_median_yen']):,}円")
    parts.append(_clip((n_runners - 8) / 8))
    notes.append(f"{n_runners}頭立て")
    if fav_odds:
        parts.append(_clip((fav_odds - 1.8) / 3.2))
        notes.append(f"1番人気の単勝 {fav_odds}倍")
    return sum(parts) / len(parts), notes


def evaluate_race(race_id: str, at: datetime | None = None, with_trends: bool = True,
                  backtest: bool = False) -> dict:
    """backtest=True: 終了済みレースを当時の条件で再現（確定オッズを使い、全戦歴はレース前日までに限定）。"""
    cfg = rules()
    log: list[dict] = []
    at = at or now_jst()

    # ---- 手順1 データ収集 -------------------------------------------------
    sb_html, sb_at = nf.fetch_shutuba(race_id)
    card = npz.parse_shutuba(sb_html, race_id, sb_at)
    past_html, _ = nf.fetch_past(race_id, max_age_hours=None if backtest else 0)
    past = {h.horse_id: h for h in npz.parse_shutuba_past(past_html)}
    jsons, o_at = nf.fetch_odds(race_id, (1, 2, 4, 5, 7, 8))
    odds = npz.parse_odds_api(jsons, o_at)
    if backtest:
        if odds.kind != "final" or not odds.official_at:
            raise ValueError(f"{race_id}: 確定オッズがない（バックテスト不可）")
        at = datetime.strptime(odds.official_at, "%Y-%m-%d %H:%M:%S").replace(tzinfo=at.tzinfo)
    active = [e for e in card.entries if not e.scratched]
    history = {e.horse_id: [h for h in npz.parse_horse_results(nf.fetch_horse_results(e.horse_id))
                            if h["date"] < card.date]          # 未来の戦歴を混ぜない
               for e in active}
    career = {hid: len(h) for hid, h in history.items()}
    q = check_quality(card, past, odds, at, career)
    lv = today_level(card.name, card.class_text)
    for e in active:
        if lv == 3 and winless(history[e.horse_id]):
            q.warnings.append(f"{e.name}: 未勝利のまま1勝クラスに出走（全{len(history[e.horse_id])}戦確認）")
    log.append({"step": 1, "name": "データ収集", "odds": odds.label(), "quality": asdict(q) | {"ok": q.ok}})
    result = {"race_id": race_id, "evaluated_at": at.isoformat(timespec="seconds"), "backtest": backtest, "card": asdict(card),
              "odds_label": odds.label(), "quality": {"ok": q.ok, "blockers": q.blockers, "warnings": q.warnings},
              "steps": log}
    if not q.ok:
        result.update(verdict="見送り", ana=None, horses=[], tickets=[], reasons=["データ品質ゲートに不合格"] + q.blockers)
        return _save(result)

    n = len(active)
    # ---- 手順2 過去10年の傾向 ---------------------------------------------
    trends = None
    if with_trends and lv is not None and lv >= cfg["trends"]["min_level"]:
        trends = race_trends(card.name, card.date, card.venue, card.surface, card.distance, cfg["trends"]["years"])
    log.append({"step": 2, "name": "過去10年の傾向", "data": trends or "対象外（OP未満）または取得なし"})

    # ---- 手順3 枠 ----------------------------------------------------------
    frame = {e.umaban: frame_score(e.waku, e.umaban, n, trends, None) for e in active}
    log.append({"step": 3, "name": "枠", "data": {u: v[1] for u, v in frame.items()}})

    # ---- 手順4 血統 --------------------------------------------------------
    blood = {}
    for e in active:
        ped = npz.parse_ped(nf.fetch_ped(e.horse_id))
        stats = npz.parse_sire_stats(nf.fetch_sire(ped["sire_id"])) if ped.get("sire_id") else {}
        blood[e.umaban] = blood_score(stats, card.surface, card.distance, ped.get("sire", "?")) + (ped, stats)
    log.append({"step": 4, "name": "血統", "data": {u: v[1] for u, v in blood.items()}})

    # ---- 手順5 トラックバイアス --------------------------------------------
    bias = track_bias(race_id, card.surface)
    log.append({"step": 5, "name": "トラックバイアス", "data": bias})

    # ---- 手順6 展開 --------------------------------------------------------
    styles = {e.horse_id: running_style(past.get(e.horse_id)) for e in active}
    pace = judge_pace(styles, n, trends)
    log.append({"step": 6, "name": "展開", "data": pace})

    # ---- 手順7 各馬の評価（オッズを使わない能力スコア → 勝率 → 期待値）-----
    w = cfg["ability"]["weights"]
    neutral = cfg["ability"]["neutral"]
    custom = CR.load_rules()          # 段階7：後から追加した補正ルール（config/custom_rules/）
    rows = []
    for e in active:
        hp = past.get(e.horse_id)
        st = styles[e.horse_id]
        f, f_notes = form_score(hp, lv)
        if f is None and career.get(e.horse_id) == 0:
            f = cfg["ability"]["no_history_form"]
        c, c_notes, flags = course_aptitude(history[e.horse_id], card.venue, card.surface, card.distance)
        bf, bf_notes = bias_fit(st["early_ratio"], e.umaban, n, bias)
        raw = {"form": f, "course": c, "frame": frame[e.umaban][0], "blood": blood[e.umaban][0],
               "bias": bf, "pace": style_fit(st, pace)}
        facts = CR.horse_facts(card=card, entry=e, flags=flags, career_runs=career.get(e.horse_id),
                               sire_stats=blood[e.umaban][3], ped=blood[e.umaban][2], style=st["style"],
                               class_level=lv)
        comps, rule_add, rules_applied = CR.apply(custom, facts, raw, neutral)
        score = 100 * sum(w[k] * (neutral if comps[k] is None else comps[k]) for k in COMPONENTS) + rule_add
        rows.append({
            "umaban": e.umaban, "waku": e.waku, "name": e.name, "horse_id": e.horse_id, "jockey": e.jockey,
            "sex_age": e.sex_age, "weight_carried": e.weight_carried,
            "score": round(score, 1), "components": comps, "rules_applied": rules_applied,
            "missing": [JP[k] for k in COMPONENTS if raw[k] is None],
            "notes": {"form": f_notes, "course": c_notes, "frame": frame[e.umaban][1], "blood": blood[e.umaban][1],
                      "bias": bf_notes, "style": f"{st['style']}（{st['n']}走）"},
            "sire": blood[e.umaban][2].get("sire", hp.sire if hp else ""), "flags": flags,
            "recent_top5": has_recent_top(hp, cfg["probability"]["longshot"]["weak_recent_top"]),
            "overseas_share": overseas_share(hp),
        })
        r = rows[-1]
        th = cfg["evidence"]
        r["thin_reasons"] = ([f"近走の{r['overseas_share']:.0%}が海外・地方（JRAと同じ物差しで比べられない）"]
                             if r["overseas_share"] >= th["max_overseas_share"] else []) + \
                            ([f"データなしの要素が{len(r['missing'])}個（{'・'.join(r['missing'])}）"]
                             if len(r["missing"]) >= th["max_missing_components"] else [])
        r["thin"] = bool(r["thin_reasons"])
    gr = cfg["ability"]["grades"]
    for r in rows:
        r["grade"] = "S" if r["score"] >= gr["S"] else "A" if r["score"] >= gr["A"] else "B" if r["score"] >= gr["B"] else "C"
    ability_win = win_probs_from_scores({r["umaban"]: r["score"] for r in rows}, cfg["probability"]["softmax_temperature"])
    mb = cfg["probability"].get("market_blend") or {}
    blended = bool(mb.get("enabled")) and all(odds.win.get(r["umaban"]) for r in rows)
    win = blend_with_market(ability_win, odds.win, mb["model_weight"]) if blended else ability_win
    ls = cfg["probability"]["longshot"]
    capped = {r["umaban"] for r in rows
              if (odds.popularity.get(r["umaban"]) or 0) >= ls["min_popularity"]
              and ((r["grade"] == ls["weak_grade"] and not r["recent_top5"]) or r["thin"])}
    win = apply_longshot_cap(win, capped, ls["capped_win_prob"])
    plc = place_probs(win)
    thr = cfg["probability"]["ev_buy_threshold"]
    for r in rows:
        u = r["umaban"]
        o = odds.win.get(u)
        r.update(win_prob=win[u], place_prob=plc[u], win_odds=o, popularity=odds.popularity.get(u),
                 ev=round(expected_value(win[u], o), 3) if o else None,
                 ability_win_prob=ability_win[u],
                 buy_line=round(blended_buy_line(u, ability_win, odds.win, mb["model_weight"], thr)
                                if blended and u not in capped else buy_line(win[u], thr), 1),
                 longshot_capped=u in capped)
    log.append({"step": 7, "name": "各馬の評価", "custom_rules": [r.id for r in custom],
                "rules_applied": {r["umaban"]: r["rules_applied"] for r in rows if r["rules_applied"]},
                "market_blend": blended, "sum_win": round(sum(win.values()), 6),
                "sum_place": round(sum(plc.values()), 6), "capped": sorted(capped)})

    # ---- 手順8 印と買い方 --------------------------------------------------
    by_prob = sorted(rows, key=lambda r: -r["win_prob"])
    marks = {}
    for sym, r in zip(("◎", "○", "▲"), by_prob):
        marks[r["umaban"]] = sym
    mk = cfg["marks"]
    # 根拠不足の馬は期待値が高く出ても「期待値馬」にしない（参考として別枠で表示）
    ev_all = [r for r in sorted(rows, key=lambda r: -(r["ev"] or 0)) if (r["ev"] or 0) > thr]
    ev_horses = [r for r in ev_all if not r["thin"]]
    ev_thin = [r for r in ev_all if r["thin"]]
    for r in ev_horses:
        marks.setdefault(r["umaban"], "☆")
    top2 = {by_prob[0]["umaban"]} | ({by_prob[1]["umaban"]} if len(by_prob) > 1 else set())
    # 本命・対抗・期待値馬・穴馬は重複させない
    dark = [r for r in ev_horses if r["umaban"] not in top2 and (r["popularity"] or 0) >= mk["dark_horse_min_popularity"]]
    ev_only = [r for r in ev_horses if r["umaban"] not in top2 and r not in dark]
    danger = [r for r in rows if r["umaban"] not in top2
              and (r["popularity"] or 99) <= mk["danger_max_popularity"] and (r["ev"] or 0) < mk["danger_max_ev"]]
    for r in rows:
        r["mark"] = marks.get(r["umaban"], "")

    # 取消・除外馬は API が負値や 999.9 を返すので、出走馬の正のオッズだけで見る
    fav_odds = min((odds.win[r["umaban"]] for r in rows if (odds.win.get(r["umaban"]) or 0) > 0), default=None)
    up, up_notes = upset_index(trends, n, fav_odds)
    ev_set = ev_horses or []
    bias_part = max((r["components"]["bias"] if r["components"]["bias"] is not None else 0.4) for r in ev_set) if ev_set else 0.4
    course_part = max((r["components"]["course"] if r["components"]["course"] is not None else 0.4) for r in ev_set) if ev_set else 0.4
    s = ana_score(AnaInputs(up, bias_part, course_part, [r["ev"] or 0 for r in ev_horses]), quality_ok=True)
    tickets = []
    if s.stake_yen:
        # 根拠不足の馬は軸・2列目に使わない（期待値0扱い）。3列目のヒモには残る
        cands = B.build_tickets(win, plc, {r["umaban"]: (0 if r["thin"] else r["ev"] or 0) for r in rows}, odds)
        tickets = B.allocate(cands, s.stake_yen, cfg["bets"]["max_tickets"][s.verdict])
        if not tickets:
            s.verdict, s.stake_yen = "見送り", 0
            s.reasons.append("条件を満たす買い目（期待値1.3超・的中確率の下限以上）がない")
    log.append({"step": 8, "name": "印と買い方", "pace_used": pace["reliable"]})

    result.update(
        verdict=s.verdict, reasons=s.reasons,
        ana={"total": s.total, "parts": s.parts, "stake_yen": s.stake_yen, "upset_notes": up_notes},
        trends=trends, bias=bias, pace=pace,
        horses=sorted(rows, key=lambda r: r["umaban"]),
        honmei=by_prob[0]["umaban"], taikou=by_prob[1]["umaban"] if len(by_prob) > 1 else None,
        ev_horses=[r["umaban"] for r in ev_only], dark_horses=[r["umaban"] for r in dark],
        ev_thin=[r["umaban"] for r in ev_thin], all_ev=[r["umaban"] for r in ev_horses],
        danger=[r["umaban"] for r in danger],
        tickets=[asdict(t) | {"text": t.text()} for t in tickets],
    )
    return _save(result)


def _save(result: dict) -> dict:
    d = result["card"]["date"] or "unknown"
    folder = "backtest" if result.get("backtest") else "evaluations"
    out = DATA_DIR / folder / d / f"{result['race_id']}_{nf.stamp()}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    result["_path"] = str(out)
    return result
