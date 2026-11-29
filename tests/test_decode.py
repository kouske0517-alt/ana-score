from pathlib import Path

from anascope.sources.netkeiba_fetch import decode
from anascope.sources.netkeiba_parse import parse_ped

F = Path(__file__).parent / "fixtures"


def test_ped_page_bytes_decode_to_correct_sire():
    # 以前は推測で Mac Roman と判定され「„Éę„Éľ„É©„Éľ„ā∑„ÉÉ„Éó」に化けていた
    raw = (F / "ped_2021105521.html").read_bytes()
    text = decode(raw, "text/html")
    assert "„" not in text
    assert parse_ped(text)["sire"] == "ルーラーシップ"


def test_meta_charset_wins_over_guessing():
    html = '<html><head><meta charset="EUC-JP"></head><body>ルーラーシップ</body></html>'
    assert "ルーラーシップ" in decode(html.encode("euc-jp"))


def test_header_charset_and_fallbacks():
    assert decode("馬".encode("cp932"), "text/html; charset=Shift_JIS") == "馬"
    assert decode("馬".encode("utf-8")) == "馬"
    assert decode("馬".encode("euc-jp")) == "馬"
