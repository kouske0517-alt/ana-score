"""段階8：発信用テキスト。

仕様（5章）：発信用の出力には人気順位・購入金額を書かない。
  short … X（旧Twitter）向け。全角140字（重み280）以内に収める
  long  … note・ブログ向けの長文（結論 → 印 → 根拠 → 不安点 → 買いライン → 買い方）
実際の投稿はしない（文章を作るだけ。スマホ画面からコピーして使う）。
"""
from __future__ import annotations

import re

from .bets import LABEL
from .report import _pct, focus_horses, race_worries

X_LIMIT = 280            # X の文字数の重み（全角1字=2、半角1字=1）
_BANNED = re.compile(r"\d+\s*番人気|\d[\d,]*\s*円")


def x_weight(s: str) -> int:
    """X の文字数カウント（簡易）：半角・ラテン文字は1、それ以外（日本語など）は2。"""
    return sum(1 if ord(ch) <= 0x10FF or 0x2000 <= ord(ch) <= 0x200D else 2 for ch in s)


def _clean(s: str) -> str:
    """人気順位・金額を消す（根拠の文から混ざり込むのを防ぐ）。"""
    s = re.sub(r"[（(]\s*\d+\s*番人気\s*[）)]", "", s)
    s = re.sub(r"\d+\s*番人気", "", s)
    return re.sub(r"[（(]?(?:目安\s*)?\d[\d,]*\s*円[）)]?", "", s).strip()


def _title(res: dict) -> str:
    c = res["card"]
    return f"{c['venue']}{c['race_no']}R {c['name']}"


def _tag(res: dict) -> str:
    name = re.sub(r"\(.*?\)|（.*?）|\s", "", res["card"]["name"])
    return f"#ANASCOPE #{name}" if name else "#ANASCOPE"


def _tickets(res: dict) -> list[str]:
    return [f"{LABEL[t['kind']]} {t['text'].split(' ', 1)[1]}" for t in res.get("tickets", [])]


def _danger(res: dict) -> list[int]:
    """危険な人気馬。印（本命・対抗）と矛盾しないよう、その2頭は除く（古い評価データ対策）。"""
    return [u for u in res.get("danger", []) if u not in (res.get("honmei"), res.get("taikou"))]


def short_post(res: dict) -> str:
    H = {h["umaban"]: h for h in res.get("horses", [])}
    head = f"【{_title(res)}】{res['verdict']}"
    if res.get("ana"):
        head += f"（穴スコア{res['ana']['total']:g}）"
    tail = _tag(res)
    if res["verdict"] == "見送り" or not H:
        why = "／".join(_clean(r) for r in res.get("reasons", [])[:2]) or "条件に合わず"
        body = [f"理由：{why}"]
    else:
        body = []
        hm = H.get(res.get("honmei"))
        if hm:
            body.append(f"◎{hm['umaban']} {hm['name']}")
        ev = [H[u] for u in res.get("all_ev", []) if u in H and u != res.get("honmei")]
        if ev:
            body.append("期待値：" + " ".join(f"☆{h['umaban']} {h['name']}" for h in ev[:3]))
        danger = [H[u] for u in _danger(res) if u in H]
        if danger:
            body.append("危険：" + " ".join(f"{h['umaban']} {h['name']}" for h in danger[:2]))
        tk = _tickets(res)
        if tk:
            body.append("買い目：" + "・".join(tk))
    # 長すぎたら後ろの行から削る（買い目は1点ずつ減らす）
    while True:
        text = "\n".join([head] + body + [tail])
        if x_weight(text) <= X_LIMIT or not body:
            break
        last = body[-1]
        if last.startswith("買い目：") and "・" in last:
            body[-1] = last.rsplit("・", 1)[0].removesuffix(" ほか") + " ほか"
        else:
            body.pop()
    assert not _BANNED.search(text), text
    return text


def long_post(res: dict) -> str:
    H = {h["umaban"]: h for h in res.get("horses", [])}
    L = [f"# {_title(res)}", "", f"**判定：{res['verdict']}**"
         + (f"　穴スコア {res['ana']['total']:g}/100" if res.get("ana") else ""),
         f"（{res['card']['surface']}{res['card']['distance']}m・{res['card']['post_time']}発走／"
         f"{_clean(res['odds_label'])}時点）", ""]
    if res["verdict"] == "見送り" or not H:
        L += ["## 見送りの理由"] + [f"- {_clean(r)}" for r in res.get("reasons", [])]
        text = "\n".join(L + ["", _tag(res)])
        assert not _BANNED.search(text), text
        return text

    a = res["ana"]
    L += ["## 結論", f"- 穴スコア内訳：" + " / ".join(f"{k} {v}" for k, v in a["parts"].items()), ""]

    def nm(u):
        h = H[u]
        return f"{h['mark']}{u} {h['name']}（評価{h['grade']}・AI勝率{_pct(h['win_prob'])}・期待値{h['ev']}）"
    L += ["## 印", f"- 本命：{nm(res['honmei'])}"]
    if res.get("taikou"):
        L += [f"- 対抗：{nm(res['taikou'])}"]
    L += ["- 期待値馬：" + ("、".join(nm(u) for u in res["ev_horses"]) or "なし"),
          "- 穴馬：" + ("、".join(nm(u) for u in res["dark_horses"]) or "なし"),
          "- 危険な人気馬：" + ("、".join(f"{u} {H[u]['name']}（期待値{H[u]['ev']}）" for u in _danger(res)) or "なし"), ""]

    pace = res.get("pace") or {}
    L += ["## 根拠"]
    for u in focus_horses(res):
        h, nt = H[u], H[u]["notes"]
        L += [f"### {h['mark']}{u} {h['name']}",
              f"- 近走：{'・'.join(nt['form'])}／コース：{'・'.join(nt['course'])}",
              f"- 枠：{'・'.join(nt['frame'])}",
              f"- 血統：{'・'.join(nt['blood'])}",
              f"- 脚質：{nt['style']}・展開{pace.get('label', '判定不能')}想定",
              f"- AI勝率 {_pct(h['win_prob'])}・単勝 {h['win_odds']}倍 → 期待値 {h['ev']}"]
        if h.get("rules_applied"):
            L += ["- 補正ルール：" + "／".join(h["rules_applied"])]
    L += ["", "## 不安点"] + [f"- {_clean(w)}" for w in race_worries(res, focus_horses(res))] + [""]

    L += ["## 買いライン（単勝がこの倍率を超えれば期待値1.3超）"]
    for u in [res["honmei"]] + ([res["taikou"]] if res.get("taikou") else []) + res.get("all_ev", []):
        h = H[u]
        bl = "届かない" if h["buy_line"] == float("inf") else f"{h['buy_line']}倍以上"
        line = f"- {h['mark']}{u} {h['name']}：{bl}"
        if line not in L:
            L.append(line)
    L += ["", "## 買い方"] + ([f"- {t}" for t in _tickets(res)] or ["- 買い目なし"])
    L += ["", "※ 期待値＝AI勝率×単勝オッズ。オッズは記載時点のもので、発走までに変わります。", "", _tag(res)]
    text = "\n".join(L)
    assert not _BANNED.search(text), text
    return text


def posts(res: dict) -> dict:
    return {"short": short_post(res), "long": long_post(res)}
