import json
import re

import pytest

from anascope.config import DATA_DIR
from anascope.post import X_LIMIT, long_post, posts, short_post, x_weight

FILES = sorted((DATA_DIR / "evaluations").glob("*/*.json"))
BANNED = re.compile(r"番人気|\d[\d,]*\s*円|人気\d")


def load(f):
    return json.loads(f.read_text(encoding="utf-8"))


@pytest.mark.parametrize("f", FILES, ids=lambda f: f.stem)
def test_no_popularity_or_money_and_fits_x(f):
    res = load(f)
    p = posts(res)
    for text in p.values():
        assert not BANNED.search(text), BANNED.search(text)
    assert x_weight(p["short"]) <= X_LIMIT
    # 本命・対抗が「危険」にも載る矛盾を出さない
    danger_line = next((l for l in p["short"].splitlines() if l.startswith("危険：")), "")
    for u in (res.get("honmei"), res.get("taikou")):
        if u:
            assert f" {u} " not in f" {danger_line.removeprefix('危険：')} "


def test_order_and_trimming():
    res = load(FILES[-1])
    res["tickets"] = res["tickets"] * 10          # 買い目が多すぎても280以内に収まる
    s = short_post(res)
    assert x_weight(s) <= X_LIMIT and "ほか" in s
    assert s.splitlines()[-1].startswith("#ANASCOPE")
    text = long_post(res)
    order = [text.index(f"## {h}") for h in ("結論", "印", "根拠", "不安点", "買いライン", "買い方")]
    assert order == sorted(order)


def test_skip_post_has_reason_only():
    res = load(FILES[-1]) | {"verdict": "見送り", "reasons": ["オッズが評価時刻より45分古い"], "horses": [],
                             "ana": None, "tickets": []}
    s = short_post(res)
    assert "見送り" in s and "45分古い" in s and "◎" not in s
    assert "## 見送りの理由" in long_post(res)


def test_x_weight():
    assert x_weight("abc") == 3 and x_weight("あいう") == 6 and x_weight("◎") == 2
