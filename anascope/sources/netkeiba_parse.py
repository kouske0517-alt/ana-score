"""netkeiba の HTML / JSON を解析する（取得はしない）。

既知の癖への対策:
- 過去走ページで馬名と父の列が入れ替わる → 馬名は horse リンク(馬ID)で特定し、出馬表の馬名と照合
- 枠順確定前は50音順 → 馬番が空なら None のまま（品質ゲートで見送り）
- 着差 0.0 → 着順と合わせて解釈。着順不明なら margin_ambiguous=True
"""
from __future__ import annotations

import json
import re
from typing import Optional

from bs4 import BeautifulSoup

from ..models import Entry, HorsePast, OddsSnapshot, PastRun, RaceCard

VENUES = {"01": "札幌", "02": "函館", "03": "福島", "04": "新潟", "05": "東京",
          "06": "中山", "07": "中京", "08": "京都", "09": "阪神", "10": "小倉"}


def _soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def _int(s: str | None) -> Optional[int]:
    m = re.search(r"-?\d+", s or "")
    return int(m.group()) if m else None


def _float(s: str | None) -> Optional[float]:
    m = re.search(r"-?\d+(?:\.\d+)?", s or "")
    return float(m.group()) if m else None


def _horse_id(href: str | None) -> Optional[str]:
    m = re.search(r"/horse/(\d{10})", href or "")
    return m.group(1) if m else None


# ---------------------------------------------------------------- レース一覧
def parse_race_list(html: str) -> list[dict]:
    s = _soup(html)
    out = []
    for li in s.select("li.RaceList_DataItem"):
        a = li.select_one("a[href*='race_id=']")
        if not a:
            continue
        rid = re.search(r"race_id=(\d{12})", a["href"]).group(1)
        text = li.get_text(" ", strip=True)
        m = re.search(r"(\d{1,2}:\d{2})", text)
        sd = re.search(r"(芝|ダ|障)(\d{3,4})m", text)
        n = re.search(r"(\d+)頭", text)
        title = li.select_one(".ItemTitle")
        out.append({
            "race_id": rid,
            "venue": VENUES.get(rid[4:6], rid[4:6]),
            "race_no": int(rid[10:12]),
            "name": title.get_text(strip=True) if title else "",
            "post_time": m.group(1) if m else "",
            "surface": sd.group(1) if sd else "",
            "distance": int(sd.group(2)) if sd else None,
            "field_size": int(n.group(1)) if n else None,
        })
    return out


# ---------------------------------------------------------------- 出馬表
def parse_shutuba(html: str, race_id: str, fetched_at: str) -> RaceCard:
    s = _soup(html)
    d1 = s.select_one(".RaceData01").get_text(" ", strip=True)
    d2 = s.select_one(".RaceData02").get_text(" ", strip=True)
    title = s.title.get_text() if s.title else ""
    name_el = s.select_one(".RaceName")
    grade = re.search(r"\((G[123]|GI{1,3}|J\.G[123])\)", title)
    sd = re.search(r"(芝|ダ|障)(\d{3,4})m", d1)
    dirm = re.search(r"m\s*(左|右|直線)\s*([A-Z外内]*)", d1)
    going = s.select_one(".RaceData01 .Item03, .RaceData01 [class^='Item04']")
    weather = s.select_one(".RaceData01 [class*='Icon_Weather']")
    date_m = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", title)
    card = RaceCard(
        race_id=race_id,
        date=f"{date_m.group(1)}-{int(date_m.group(2)):02d}-{int(date_m.group(3)):02d}" if date_m else "",
        venue=VENUES.get(race_id[4:6], race_id[4:6]),
        race_no=int(race_id[10:12]),
        name=(name_el.get_text(strip=True) if name_el else "") + (f"({grade.group(1)})" if grade else ""),
        post_time=(re.search(r"(\d{1,2}:\d{2})発走", d1) or [None, ""])[1],
        surface=sd.group(1) if sd else "",
        distance=int(sd.group(2)) if sd else None,
        direction=dirm.group(1) if dirm else "",
        course_note=dirm.group(2) if dirm else "",
        going=(("予報" if "予報" in d1 else "") + going.get_text(strip=True)) if going else "",
        weather=weather.get("title", "") if weather else "",
        class_text=d2,
        field_size=_int((re.search(r"(\d+)頭", d2) or [None, ""])[0]),
        fetched_at=fetched_at,
    )
    seen = set()
    for tr in s.select("table.Shutuba_Table tr.HorseList"):
        a = tr.select_one("td.HorseInfo a[href*='/horse/']")
        if not a:
            continue
        hid = _horse_id(a["href"])
        if hid in seen:
            continue
        seen.add(hid)
        tds = tr.select("td")
        waku_td = tr.select_one("td[class^='Waku']")
        uma_td = tr.select_one("td[class^='Umaban']")
        weight_td = tr.select_one("td.Weight")
        jockey = tr.select_one("td.Jockey")
        trainer = tr.select_one("td.Trainer")
        barei = tr.select_one("td.Barei")
        kinryo = barei.find_next_sibling("td") if barei else None
        card.entries.append(Entry(
            horse_id=hid,
            name=a.get_text(strip=True),
            waku=_int(waku_td.get_text()) if waku_td else None,
            umaban=_int(uma_td.get_text()) if uma_td else None,
            sex_age=barei.get_text(strip=True) if barei else "",
            weight_carried=_float(kinryo.get_text()) if kinryo else None,
            jockey=jockey.get_text(strip=True) if jockey else "",
            trainer=trainer.get_text(" ", strip=True) if trainer else "",
            body_weight=weight_td.get_text(strip=True) if weight_td else "",
            scratched="Cancel" in " ".join(tr.get("class", [])) or any("取消" in td.get_text() or "除外" in td.get_text() for td in tds),
        ))
    return card


# ---------------------------------------------------------------- 過去5走（馬柱）
_D05 = re.compile(r"(芝|ダ|障)(\d{3,4})(?:\(([^)]*)\))?")
_D03 = re.compile(r"(\d+)頭\s+(\d+)番\s+(\d+)人\s+(.+?)\s+(\d+(?:\.\d)?)")


def _margin(raw: str, finish: Optional[int], finish_raw: str = "") -> tuple[Optional[float], bool]:
    v = _float(raw)
    if v is None:
        return None, False
    if v == 0.0:
        # 1着なら「ハナ差勝ち/同着」、2着以下なら「ハナ差負け」。着順不明なら区別不能
        # 「除」「中」「取」など着順の無い走は勝ち負けの問題ではないので曖昧扱いしない
        return 0.0, finish is None and not finish_raw
    return v, False


def parse_shutuba_past(html: str, names_by_id: dict[str, str] | None = None) -> list[HorsePast]:
    """names_by_id: 出馬表の 馬ID→馬名。列入れ替わりの検出に使う。"""
    s = _soup(html)
    out = []
    for tr in s.select("table.Shutuba_Past5_Table tr.HorseList"):
        info = tr.select_one("td.Horse_Info")
        a = info.select_one("a[href*='/horse/']") if info else None
        if not a:
            continue
        hid = _horse_id(a["href"])
        cols = {c: (info.select_one(f".{c}").get_text(strip=True) if info.select_one(f".{c}") else "")
                for c in ("Horse01", "Horse02", "Horse03", "Horse04")}
        link_name = a.get_text(strip=True)
        # 父は「馬名でない方」。Horse01/02 のどちらに馬名が来ても対応する（列入れ替わり対策）
        sire = cols["Horse02"] if cols["Horse01"] == link_name else cols["Horse01"]
        hp = HorsePast(horse_id=hid, name=link_name, sire=sire, dam=cols["Horse03"],
                       broodmare_sire=cols["Horse04"].strip("()"))
        for td in tr.select("td.Past"):
            hp.runs.append(_parse_past_cell(td))
        out.append(hp)
    return out


def _txt(el) -> str:
    return el.get_text(" ", strip=True) if el else ""


def _parse_past_cell(td) -> PastRun:
    d1 = td.select_one(".Data01")
    date_venue = _txt(d1.select_one("span")) if d1 else ""
    dm = re.match(r"(\d{4})\.(\d{2})\.(\d{2})\s*(\S+)?", date_venue)
    finish_raw = _txt(d1.select_one(".Num")) if d1 else ""
    finish = int(finish_raw) if finish_raw.isdigit() else None
    d2 = td.select_one(".Data02")
    grade_el = d2.select_one("[class*='Icon_GradeType']") if d2 else None
    grade = _txt(grade_el)
    race_name = _txt(d2).replace(grade, "").strip() if d2 else ""
    d5 = _txt(td.select_one(".Data05"))
    m5 = _D05.search(d5)
    going_el = td.select_one(".Data05 strong")
    d3 = _txt(td.select_one(".Data03"))
    m3 = _D03.search(d3)
    d6 = _txt(td.select_one(".Data06"))
    m6 = re.match(r"([\d-]+)?\s*\(([\d.]+)\)\s*(\S+)?", d6)
    d7 = td.select_one(".Data07")
    other = _txt(d7.select_one("a")) if d7 else ""
    margin_raw = _txt(d7).replace(other, "").strip() if d7 else ""
    msec, amb = _margin(margin_raw, finish, finish_raw)
    return PastRun(
        date=f"{dm.group(1)}-{dm.group(2)}-{dm.group(3)}" if dm else "",
        venue=(dm.group(4) or "") if dm else "",
        race_name=race_name, grade=grade,
        surface=m5.group(1) if m5 else "", distance=int(m5.group(2)) if m5 else None,
        course_note=(m5.group(3) or "") if m5 else "",
        going=_txt(going_el),
        field_size=int(m3.group(1)) if m3 else None,
        umaban=int(m3.group(2)) if m3 else None,
        popularity=int(m3.group(3)) if m3 else None,
        finish=finish, finish_raw=finish_raw,
        jockey=m3.group(4) if m3 else "",
        weight_carried=float(m3.group(5)) if m3 else None,
        passing=(m6.group(1) or "") if m6 else "",
        last3f=float(m6.group(2)) if m6 else None,
        body_weight=(m6.group(3) or "") if m6 else "",
        winner_or_second=other, margin_raw=margin_raw, margin_sec=msec, margin_ambiguous=amb,
    )


# ---------------------------------------------------------------- 全戦歴
def parse_horse_results(html: str) -> list[dict]:
    """db.netkeiba.com/horse/result/{id}/ の全戦歴。初ダート等の判定はこれで行う。"""
    s = _soup(html)
    t = s.select_one("table.db_h_race_results")
    if not t:
        return []
    heads = [th.get_text(strip=True) for th in t.select("thead th")]
    idx = {h: i for i, h in enumerate(heads)}
    rows = []
    for tr in t.select("tbody tr"):
        tds = [td.get_text(strip=True) for td in tr.select("td")]
        g = lambda k: tds[idx[k]] if k in idx and idx[k] < len(tds) else ""
        dist = g("距離")
        rows.append({
            "date": g("日付").replace("/", "-"),
            "venue_raw": g("開催"),
            "race_name": g("レース名"),
            "field_size": _int(g("頭数")),
            "umaban": _int(g("馬番")),
            "odds": _float(g("オッズ")),
            "popularity": _int(g("人気")),
            "finish": int(g("着順")) if g("着順").isdigit() else None,
            "finish_raw": g("着順"),
            "jockey": g("騎手"),
            "weight_carried": _float(g("斤量")),
            "surface": dist[:1],
            "distance": _int(dist),
            "going": g("馬場"),
            "time": g("タイム"),
            "margin": g("着差"),
            "passing": g("通過"),
            "pace": g("ペース"),
            "last3f": _float(g("上り")),
            "body_weight": g("馬体重"),
            "winner_or_second": g("勝ち馬(2着馬)"),
        })
    return rows


# ---------------------------------------------------------------- オッズ API
def parse_odds_api(jsons: dict[str, str], fetched_at: str) -> OddsSnapshot:
    """jsons: {"win": .., "place": .., "umaren": .., "wide": .., "sanrenpuku": .., "sanrentan": ..}"""
    w = json.loads(jsons["win"])
    status = w.get("status", "")
    data = w.get("data") or {}
    if not data or not data.get("odds"):
        return OddsSnapshot(kind="none", status_raw=status, official_at=None, fetched_at=fetched_at)
    kind = {"middle": "live", "result": "final", "yoso": "forecast"}.get(status, "forecast")
    snap = OddsSnapshot(kind=kind, status_raw=status, official_at=data.get("official_datetime"),
                        fetched_at=fetched_at)
    for uma, vals in (data["odds"].get("1") or {}).items():
        v = _float(vals[0])
        snap.win[int(uma)] = v if v not in (None, 0.0) else None
        snap.popularity[int(uma)] = _int(vals[2])
    if jsons.get("place"):
        p = json.loads(jsons["place"]).get("data") or {}
        for uma, vals in ((p.get("odds") or {}).get("2") or {}).items():
            snap.place[int(uma)] = (_float(vals[0]), _float(vals[1]))
    for name, code in (("umaren", "4"), ("wide", "5"), ("sanrenpuku", "7"), ("sanrentan", "8")):
        if not jsons.get(name):
            continue
        d = json.loads(jsons[name]).get("data") or {}
        table = {}
        for key, vals in ((d.get("odds") or {}).get(code) or {}).items():
            nums = tuple(int(key[i:i + 2]) for i in range(0, len(key), 2))
            lo = _float(vals[0])
            if lo:
                table[nums] = lo  # ワイドは下限オッズを採用（保守的）
        snap.combos[name] = table
    return snap


# ---------------------------------------------------------------- 結果
def parse_result(html: str) -> dict:
    s = _soup(html)
    t = s.select_one("table.RaceTable01")
    if not t:
        return {"available": False}
    heads = [th.get_text(strip=True) for th in t.select("tr th")]
    rows = []
    for tr in t.select("tr.HorseList"):
        tds = [td.get_text(" ", strip=True) for td in tr.select("td")]
        row = dict(zip(heads, tds))
        rows.append({
            "finish": int(row.get("着順", "")) if row.get("着順", "").isdigit() else None,
            "waku": _int(row.get("枠")), "umaban": _int(row.get("馬番")),
            "name": row.get("馬名", ""), "popularity": _int(row.get("人気")),
            "win_odds": _float(row.get("単勝オッズ")), "last3f": _float(row.get("後3F")),
            "sex_age": row.get("性齢", ""), "weight_carried": _float(row.get("斤量")),
            "horse_id": _horse_id((tr.select_one("a[href*='/horse/']") or {}).get("href")),
            "passing": row.get("コーナー通過順", ""), "margin": row.get("着差", ""),
        })
    payouts = {}
    for tr in s.select("table.Payout_Detail_Table tr"):
        kind = (tr.get("class") or [""])[0]
        res = tr.select_one("td.Result")
        pay = tr.select_one("td.Payout")
        if not res or not pay:
            continue
        groups = [[li.get_text(strip=True) for li in ul.select("li") if li.get_text(strip=True)]
                  for ul in res.select("ul")]
        if not groups:  # 単勝・複勝は1頭ずつ
            groups = [[x.get_text(strip=True)] for x in res.select("span") if x.get_text(strip=True)]
        yen = [int(x.replace(",", "")) for x in re.findall(r"[\d,]+(?=円)", pay.get_text())]
        payouts[kind] = [{"numbers": [int(n) for n in g], "yen": y} for g, y in zip(groups, yen)]
    laps = [tr.get_text(" ", strip=True) for tr in s.select("table.Race_HaronTime tr")]
    corners = {}
    for tr in s.select("table.Corner_Num tr"):
        th, td = tr.select_one("th"), tr.select_one("td")
        if th and td and td.get_text(strip=True):
            corners[th.get_text(strip=True)] = td.get_text("", strip=True)
    pos4 = corner_positions(corners.get("4コーナー", "")) if corners else {}
    for r in rows:
        r["corner4_pos"] = pos4.get(r["umaban"])
    d1 = s.select_one(".RaceData01")
    sd = re.search(r"(芝|ダ|障)(\d{3,4})m", d1.get_text(" ", strip=True)) if d1 else None
    name_el = s.select_one(".RaceName")
    meta = {"name": name_el.get_text(strip=True) if name_el else "",
            "surface": sd.group(1) if sd else "", "distance": int(sd.group(2)) if sd else None,
            "going": _txt(s.select_one(".RaceData01 [class^='Item0']")), "n_runners": len(rows)}
    pace = s.select_one(".RapPace_Title")
    return {"available": bool(rows), "meta": meta, "rows": rows, "payouts": payouts, "laps": laps, "corners": corners,
            "pace": pace.get_text(strip=True) if pace else ""}


def corner_positions(text: str) -> dict[int, int]:
    """'1(12,13)2,8(3,5,15)…' → {馬番: 通過順位}。括弧内は併走（同順位扱い）、'-'/'='は差あり。"""
    pos: dict[int, int] = {}
    rank = 1
    for tok in re.findall(r"\([^)]*\)|\d+", text.replace("*", "")):
        nums = [int(x) for x in re.findall(r"\d+", tok)]
        for n in nums:
            pos[n] = rank
        rank += len(nums)
    return pos


# ---------------------------------------------------------------- 血統・種牡馬
def parse_ped(html: str) -> dict:
    """血統表から 父・母父 の名前とID。"""
    s = _soup(html)
    t = s.select_one("table.blood_table")
    if not t:
        return {}
    rows = t.select("tr")
    def first_horse(td):
        a = td.select_one("a[href*='/horse/']") if td else None
        return (a.get_text(strip=True), _sire_id(a["href"])) if a else ("", None)
    # 1行目の rowspan 最大セル=父、母側の先頭行(半分の位置)の2列目=母父
    sire = first_horse(rows[0].select_one("td"))
    half = rows[len(rows) // 2] if rows else None
    tds = half.select("td") if half else []
    bms = first_horse(tds[1]) if len(tds) > 1 else ("", None)
    return {"sire": sire[0], "sire_id": sire[1], "bms": bms[0], "bms_id": bms[1]}


def _sire_id(href: str) -> Optional[str]:
    m = re.search(r"/horse/(?:ped/|sire/)?([0-9a-z]{10})", href or "")
    return m.group(1) if m else None


def parse_sire_stats(html: str) -> dict:
    """産駒成績の累計行: 芝/ダの出走・勝利と平均距離。"""
    s = _soup(html)
    t = s.select_one("table.nk_tb_common")
    if not t:
        return {}
    for tr in t.select("tr"):
        tds = [c.get_text(strip=True).replace(",", "") for c in tr.select("td")]
        # 列: 累計,順位,出走頭数,勝馬頭数,出走回数,勝利回数,重賞(出,勝),特別(出,勝),平場(出,勝),芝(出,勝),ダ(出,勝),勝馬率,EI,賞金,平均距離芝,平均距離ダ,代表馬
        if tds and tds[0] == "累計" and len(tds) >= 21:
            num = lambda x: float(x.rstrip("%")) if re.fullmatch(r"[\d.]+%?", x) else None
            return {
                "turf_starts": num(tds[12]), "turf_wins": num(tds[13]),
                "dirt_starts": num(tds[14]), "dirt_wins": num(tds[15]),
                "avg_dist_turf": num(tds[19]), "avg_dist_dirt": num(tds[20]),
            }
    return {}
