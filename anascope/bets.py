"""手順8の買い目。AI勝率から各券種の的中確率（Harville法）を出し、実際の組合せオッズと掛けて期待値を出す。

ルール:
- 1列目（軸）は期待値1.3超の馬だけ
- 2列目（相手）は期待値 axis_min_ev 以上の馬だけ（人気でも期待値のない馬は置かない）
- 3列目（3連系のヒモ）は AI複勝率の上位
- 券種を問わず、買い目の期待値が 1.3 超のものだけを残す
Harville法は人気薄の組合せ確率をやや過大に出す傾向があるため、的中確率の下限も設ける。
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import permutations

from .config import rules

LABEL = {"win": "単勝", "place": "複勝", "wide": "ワイド", "umaren": "馬連", "sanrenpuku": "3連複", "sanrentan": "3連単"}


@dataclass
class Ticket:
    kind: str
    horses: tuple
    prob: float
    odds: float
    ev: float
    stake: int = 0

    def text(self) -> str:
        sep = "→" if self.kind == "sanrentan" else "-"
        return f"{LABEL[self.kind]} {sep.join(str(h) for h in self.horses)}"


def ordered_triples(win: dict[int, float]) -> dict[tuple, float]:
    out = {}
    for a, b, c in permutations(win, 3):
        pa = win[a]
        pb = win[b] / (1 - pa) if pa < 1 else 0
        pc = win[c] / (1 - pa - win[b]) if pa + win[b] < 1 else 0
        out[(a, b, c)] = pa * pb * pc
    return out


def combo_probs(win: dict[int, float]) -> dict[str, dict[tuple, float]]:
    tri = ordered_triples(win)
    umaren, wide, trio = {}, {}, {}
    for (a, b, c), p in tri.items():
        k2 = tuple(sorted((a, b)))
        umaren[k2] = umaren.get(k2, 0) + p
        for x, y in ((a, b), (a, c), (b, c)):
            k = tuple(sorted((x, y)))
            wide[k] = wide.get(k, 0) + p
        k3 = tuple(sorted((a, b, c)))
        trio[k3] = trio.get(k3, 0) + p
    return {"umaren": umaren, "wide": wide, "sanrenpuku": trio, "sanrentan": tri}


def build_tickets(win: dict[int, float], place: dict[int, float], ev: dict[int, float], odds) -> list[Ticket]:
    cfg = rules()["bets"]
    thr = rules()["probability"]["ev_buy_threshold"]
    min_ev2 = rules()["probability"]["axis_min_ev"]
    axis = sorted([h for h in ev if ev[h] > thr], key=lambda h: -ev[h])[: cfg["max_axis"]]
    if not axis:
        return []
    col2 = sorted([h for h in ev if ev[h] >= min_ev2], key=lambda h: -place[h])[: cfg["max_col2"]]
    col3 = sorted(win, key=lambda h: -place[h])[: cfg["max_col3"]]
    probs = combo_probs(win)
    cands: list[Ticket] = []

    def add(kind, key, p, o):
        if o and p >= cfg["min_hit_prob"].get(kind, 0) and p * o > thr:
            cands.append(Ticket(kind, key, p, o, round(p * o, 2)))

    for h in axis:
        add("win", (h,), win[h], odds.win.get(h))
        lo = (odds.place.get(h) or (None, None))[0]
        add("place", (h,), place[h], lo)
        for m in col2:
            if m == h:
                continue
            k = tuple(sorted((h, m)))
            add("wide", k, probs["wide"].get(k, 0), odds.combos.get("wide", {}).get(k))
            add("umaren", k, probs["umaren"].get(k, 0), odds.combos.get("umaren", {}).get(k))
            for t in col3:
                if t in (h, m):
                    continue
                k3 = tuple(sorted((h, m, t)))
                add("sanrenpuku", k3, probs["sanrenpuku"].get(k3, 0), odds.combos.get("sanrenpuku", {}).get(k3))
                add("sanrentan", (h, m, t), probs["sanrentan"].get((h, m, t), 0),
                    odds.combos.get("sanrentan", {}).get((h, m, t)))
    # 重複除去（3連複は軸違いで同じ組が出る）
    uniq = {}
    for t in cands:
        uniq.setdefault((t.kind, t.horses), t)
    return list(uniq.values())


def allocate(tickets: list[Ticket], budget: int, max_tickets: int) -> list[Ticket]:
    """的中確率×優位性（Kelly的な p*(EV-1)）の大きい順に選び、予算を比例配分（100円単位）。"""
    if not tickets or budget <= 0:
        return []
    ranked = sorted(tickets, key=lambda t: -(t.prob * (t.ev - 1)))
    chosen = ranked[: min(max_tickets, budget // 100)]
    weights = [max((t.prob * t.odds - 1) / max(t.odds - 1, 1e-9), 1e-6) for t in chosen]
    total = sum(weights)
    for t, w in zip(chosen, weights):
        t.stake = max(100, int(round(budget * w / total / 100)) * 100)
    # 丸めで予算を超えたら、配分の小さい順に100円ずつ削る
    while sum(t.stake for t in chosen) > budget:
        t = max((t for t in chosen if t.stake > 100), key=lambda t: t.stake, default=None)
        if t is None:
            chosen.pop()
            continue
        t.stake -= 100
    return [t for t in chosen if t.stake > 0]
