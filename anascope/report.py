"""予想レポート（Markdown）。結論 → 印 → 根拠 → 不安点 → 買いライン → 買い方。"""
from __future__ import annotations

from .bets import LABEL

JP = {"form": "近走", "course": "コース適性", "frame": "枠", "blood": "血統", "bias": "バイアス", "pace": "展開"}


def _pct(x):
    return f"{x * 100:.1f}%"


def _horse_lines(r: dict, res: dict) -> list[str]:
    c, nt = r["components"], r["notes"]
    pace = res.get("pace") or {}
    lines = [
        f"- 枠：{r['waku']}枠{r['umaban']}番 / " + ("・".join(nt["frame"]) or "データなし"),
        f"- 血統：父{r['sire']} / " + "・".join(nt["blood"]),
        f"- 脚質：{nt['style']}",
        f"- 展開：{pace.get('label', '判定不能')}想定 → " + ("判定不能のため評価に使っていない" if c["pace"] is None
                                                        else f"合致度 {c['pace']:.2f}"),
        "- バイアス：" + "・".join(nt["bias"]) + ("" if c["bias"] is None else f"（合致度 {c['bias']:.2f}）"),
        "- 近走：" + "・".join(nt["form"]) + "／コース：" + "・".join(nt["course"]),
        f"- 人気とのズレ：AI勝率 {_pct(r['win_prob'])} に対し単勝 {r['win_odds']}倍（{r['popularity']}番人気）"
        f" → 期待値 {r['ev']}",
    ]
    if r.get("rules_applied"):
        lines.append("- 補正ルール：" + "／".join(r["rules_applied"]))
    return lines


def _worries(r: dict) -> list[str]:
    out = []
    if r["missing"]:
        out.append(f"データなしで中立扱いの要素：{'・'.join(r['missing'])}")
    for k, v in r["components"].items():
        if v is not None and v < 0.35:
            out.append(f"{JP[k]}の評価が低い（{v:.2f}）")
    if r["flags"].get("first_surface"):
        out.append("今回が初めての芝/ダート（全戦歴で確認）")
    if r["longshot_capped"]:
        out.append("10番人気以下で根拠が薄いため勝率を1%に抑えている")
    out += r.get("thin_reasons", [])
    return out


def focus_horses(res: dict) -> list[int]:
    """根拠を出す馬（本命・対抗・期待値馬・穴馬）を重複なしで。"""
    focus = [res["honmei"]] + ([res["taikou"]] if res.get("taikou") else []) + res["ev_horses"] + res["dark_horses"]
    return list(dict.fromkeys(focus))


def race_worries(res: dict, units) -> list[str]:
    H = {r["umaban"]: r for r in res["horses"]}
    out = []
    for u in units:
        w = _worries(H[u])
        if w:
            out.append(f"{u} {H[u]['name']}：" + "／".join(w))
    if not (res.get("pace") or {}).get("reliable"):
        out.append("展開は判定不能（本命の判断には使っていない）")
    if not (res.get("bias") or {}).get("reliable"):
        out.append(f"トラックバイアスのサンプルが少ない（{(res.get('bias') or {}).get('races', 0)}R）")
    out += res["quality"]["warnings"][:8]
    return out


def render(res: dict) -> str:
    c = res["card"]
    head = f"# {c['venue']}{c['race_no']}R {c['name']} {c['surface']}{c['distance']}m（{c['post_time']}発走）"
    L = [head, "", f"**判定：{res['verdict']}**" + (f"　穴スコア {res['ana']['total']}/100" if res.get("ana") else ""),
         f"オッズ：{res['odds_label']}", f"評価時刻：{res['evaluated_at']}", ""]
    if res["verdict"] == "見送り" and not res.get("horses"):
        L += ["## 見送りの理由"] + [f"- {x}" for x in res["reasons"]]
        return "\n".join(L)

    H = {r["umaban"]: r for r in res["horses"]}
    a = res["ana"]
    L += ["## 結論"]
    if res["verdict"] == "見送り":
        L += [f"- 見送り：{'／'.join(res['reasons'])}"]
    else:
        L += [f"- {res['verdict']}（目安 {a['stake_yen']:,}円）"]
    L += [f"- 穴スコア内訳：" + " / ".join(f"{k} {v}" for k, v in a["parts"].items()),
          f"- 波乱度の根拠：{'・'.join(a['upset_notes'])}", ""]

    L += ["## 印"]
    def nm(u):
        r = H[u]
        return f"{r['mark']}{u} {r['name']}（評価{r['grade']}・AI勝率{_pct(r['win_prob'])}・期待値{r['ev']}）"
    def top(u):
        r = H[u]
        note = "" if (r["ev"] or 0) > 1.3 else "　※能力は上位だが期待値1.3以下（人気先行。軸にはしない）" if (r["ev"] or 0) < 1.0 else "　※期待値1.3以下"
        return nm(u) + note
    L += [f"- 本命：{top(res['honmei'])}"]
    if res.get("taikou"):
        L += [f"- 対抗：{top(res['taikou'])}"]
    L += ["- 期待値馬：" + ("、".join(nm(u) for u in res["ev_horses"]) or "なし")]
    L += ["- 穴馬（期待値で狙う）：" + ("、".join(nm(u) for u in res["dark_horses"]) or "なし")]
    L += ["- 根拠不足（期待値は高く出ているが参考扱い・買わない）：" + ("、".join(
        f"{u} {H[u]['name']}（期待値{H[u]['ev']}／{'・'.join(H[u]['thin_reasons'])}）" for u in res.get("ev_thin", [])) or "なし")]
    L += ["- 危険な人気馬：" + ("、".join(f"{u} {H[u]['name']}（{H[u]['popularity']}番人気・期待値{H[u]['ev']}）"
                                   for u in res["danger"]) or "なし"), ""]

    L += ["## 根拠"]
    seen = focus_horses(res)
    for u in seen:
        L += [f"### {H[u]['mark']}{u} {H[u]['name']}"] + _horse_lines(H[u], res)
    L += [""]

    L += ["## 不安点"] + [f"- {w}" for w in race_worries(res, seen)] + [""]
    pace = res.get("pace") or {}

    L += ["## 買いライン（単勝がこの倍率を超えれば期待値1.3超）", "",
          "| 印 | 馬番 | 馬名 | 評価 | 能力 | 能力のみ勝率 | AI勝率 | AI複勝率 | 単勝 | 期待値 | 買いライン |",
          "|---|---:|---|:-:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in sorted(res["horses"], key=lambda r: -r["win_prob"]):
        ev = f"{r['ev']}※" if r.get("thin") else r["ev"]
        bl = "どの倍率でも届かない" if r["buy_line"] == float("inf") else f"{r['buy_line']}倍"
        L += [f"| {r['mark']} | {r['umaban']} | {r['name']} | {r['grade']} | {r['score']} | {_pct(r.get('ability_win_prob', r['win_prob']))} | {_pct(r['win_prob'])} | "
              f"{_pct(r['place_prob'])} | {r['win_odds']} | {ev} | {bl} |"]
    L += ["", "能力のみ勝率＝オッズを使わない能力評価だけの勝率。AI勝率＝それを単勝オッズと組み合わせた期待値計算用の勝率。",
          "買いライン＝他の馬のオッズが今のままのとき、この馬の単勝がこれを超えれば期待値1.3超。",
          "※ 根拠不足（海外・地方中心、またはデータなしの要素が多い）。期待値は参考値で、買い対象にしない。"]
    L += [""]

    L += ["## 買い方"]
    if res["tickets"]:
        L += ["| 券種 | 買い目 | 金額 | オッズ | AI的中率 | 期待値 |", "|---|---|---:|---:|---:|---:|"]
        for t in res["tickets"]:
            L += [f"| {LABEL[t['kind']]} | {t['text'].split(' ', 1)[1]} | {t['stake']:,}円 | {t['odds']} | {_pct(t['prob'])} | {t['ev']} |"]
        L += [f"\n合計 {sum(t['stake'] for t in res['tickets']):,}円"]
    else:
        L += ["- 買い目なし"]
    L += ["", "## 手順ログ"]
    tr = res.get("trends")
    if tr:
        L += [f"- 過去の同レース：{tr['editions']}回分（同条件のみ。条件違いで除外 {len(tr['excluded_other_condition'])}回）"
              f"／1番人気 {tr['fav_win'][0]}勝{tr['fav_win'][1]}回／勝ち馬4角位置平均 {tr['winner_c4_ratio_mean']}"
              f"／未対応：{'・'.join(tr['not_covered'])}"]
    b = res.get("bias") or {}
    L += [f"- バイアス：{b.get('in_out_label')}・{b.get('front_back_label')}（{b.get('races')}R・3着内{b.get('top3_horses')}頭）"]
    L += [f"- 展開：{pace.get('label')}（{pace.get('reason')}）→ {pace.get('favor', '-')}向き"]
    return "\n".join(L)
