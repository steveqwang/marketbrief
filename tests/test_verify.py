from marketbrief.evidence import Evidence
from marketbrief.report import Report
from marketbrief.verify import check, unsupported_numbers

QUOTE = {
    "symbol": "AAPL",
    "name": "Apple",
    "date": "2026-12-04",
    "close": 234.28,
    "prev_close": 239.6,
    "change": -5.32,
    "change_pct": -2.22,
    "return_5d_pct": 0.57,
    "return_20d_pct": -0.21,
    "volatility_20d_pct": 23.8,
    "volume": 1,
}


def evidence() -> Evidence:
    ev = Evidence()
    ev.quotes["AAPL"] = QUOTE
    ev.news["AAPL"] = {"aapl-1": {"id": "aapl-1"}}
    ev.errors["ZZZZ"] = "unknown symbol"
    return ev


def report(**sym) -> Report:
    base = {
        "symbol": "AAPL",
        "summary": "AAPL fell 2.22% to 234.28.",
        "key_figures": [{"metric": "close", "value": 234.28}],
        "news_ids": [],
        "watch": "",
    }
    base.update(sym)
    return Report(
        headline="Mixed day.",
        overview="One of two symbols had data.",
        symbols=[base],
        unavailable=[{"symbol": "ZZZZ", "reason": "unknown"}],
    )


def codes(issues):
    return sorted(i.code for i in issues)


def test_clean_report_passes():
    assert check(report(), evidence(), ["AAPL", "ZZZZ"]) == []


def test_rounded_numbers_are_accepted():
    assert unsupported_numbers("down 2.2%, about 2%, at $234.28 in 2026", {-2.22, 2.22, 234.28}) == []


def test_invented_number_is_flagged():
    issues = check(report(summary="AAPL fell 3.10% to 234.28."), evidence(), ["AAPL", "ZZZZ"])
    assert codes(issues) == ["unsupported_number"]


def test_wrong_key_figure():
    bad = report(key_figures=[{"metric": "change_pct", "value": -2.5}])
    assert codes(check(bad, evidence(), ["AAPL", "ZZZZ"])) == ["wrong_figure"]


def test_citation_must_come_from_get_news():
    assert codes(check(report(news_ids=["aapl-9"]), evidence(), ["AAPL", "ZZZZ"])) == ["bad_citation"]
    assert check(report(news_ids=["aapl-1"]), evidence(), ["AAPL", "ZZZZ"]) == []


def test_advice_is_flagged_but_description_is_not():
    assert check(report(watch="Selling pressure into the close."), evidence(), ["AAPL", "ZZZZ"]) == []
    issues = check(report(watch="We recommend adding on weakness."), evidence(), ["AAPL", "ZZZZ"])
    assert codes(issues) == ["advice"]
    issues = check(report(summary="AAPL is a strong buy here."), evidence(), ["AAPL", "ZZZZ"])
    assert "advice" in codes(issues)


def test_coverage_rules():
    r = report()
    r.unavailable = []
    assert codes(check(r, evidence(), ["AAPL", "ZZZZ"])) == ["unflagged_unavailable"]
    assert codes(check(report(), evidence(), ["ZZZZ"])) == ["unrequested_symbol"]
    ev = evidence()
    ev.quotes["MSFT"] = {**QUOTE, "symbol": "MSFT"}
    assert codes(check(report(), ev, ["AAPL", "MSFT", "ZZZZ"])) == ["missing_symbol"]
