import json

from anascope.config import DATA_DIR
from anascope.site import build, render_race

SAMPLE = sorted((DATA_DIR / "evaluations").glob("*/*.json"))[-1]


def _data_dir(tmp_path, evaluations):
    d = tmp_path / "data"
    for i, ev in enumerate(evaluations):
        p = d / "evaluations" / ev["card"]["date"] / f"{ev['race_id']}_{i}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(ev, ensure_ascii=False), encoding="utf-8")
    (d / "records").mkdir(parents=True)
    return d


def test_build_writes_index_and_race_pages(tmp_path):
    ev = json.loads(SAMPLE.read_text(encoding="utf-8"))
    older = ev | {"evaluated_at": "2000-01-01T00:00:00+09:00", "verdict": "見送り"}
    out = build(tmp_path / "site", _data_dir(tmp_path, [older, ev]))
    index = (out / "index.html").read_text(encoding="utf-8")
    pages = sorted((out / "race").glob("*.html"))
    assert len(pages) == 2
    # トップには各レースの最新評価だけが載る
    assert index.count(ev["card"]["name"]) == 1
    assert f'race/{ev["race_id"]}_1.html' in index
    assert 'name="viewport"' in index
    # 詳細ページには評価履歴へのリンクが両方ある
    page = pages[1].read_text(encoding="utf-8")
    assert f'{ev["race_id"]}_0.html' in page and f'{ev["race_id"]}_1.html' in page


def test_race_page_order_and_escaping():
    ev = json.loads(SAMPLE.read_text(encoding="utf-8"))
    ev["horses"][0]["name"] = "<script>x</script>"
    html = render_race(ev)
    assert "<script>x</script>" not in html and "&lt;script&gt;" in html
    order = [html.index(f"<h2>{h}</h2>") for h in ("印", "根拠", "不安点", "買いライン", "買い方")]
    assert order == sorted(order)


def test_skip_without_horses_shows_reasons():
    ev = json.loads(SAMPLE.read_text(encoding="utf-8"))
    ev |= {"verdict": "見送り", "reasons": ["枠順が未確定"], "horses": [], "ana": None, "tickets": []}
    html = render_race(ev)
    assert "枠順が未確定" in html and "<h2>買い方</h2>" not in html


def test_empty_data_dir(tmp_path):
    out = build(tmp_path / "site", _data_dir(tmp_path, []))
    assert "評価済みのレースはまだありません" in (out / "index.html").read_text(encoding="utf-8")
