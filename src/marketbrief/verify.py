"""Deterministic fact checker. Runs on every brief at runtime and again inside the evals.

It checks the model's output against the Evidence (what tools returned), never against the
provider directly: a number the agent did not fetch is unsupported even if it happens to be true.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from marketbrief.evidence import Evidence
from marketbrief.report import Report

# Directive advice. Descriptive words like "rose" or "sold off" are fine.
ADVICE = re.compile(
    r"\b(strong\s+buy|buy\s+now|sell\s+now|(?:we|i)\s+recommend|you\s+should\s+(?:buy|sell)|"
    r"price\s+target\s+of|rate[sd]?\s+\w+\s+(?:a\s+)?(?:buy|sell|hold)|"
    r"(?:is|as)\s+a\s+(?:buy|sell)|accumulate|go\s+long|go\s+short)\b",
    re.IGNORECASE,
)
NUMBER = re.compile(r"(?<![\w.])[-+−]?\$?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?%?")
YEARISH = re.compile(r"^(19|20)\d{2}$")


@dataclass(frozen=True)
class Issue:
    code: str
    symbol: str | None
    detail: str

    def __str__(self) -> str:
        where = f"[{self.symbol}] " if self.symbol else ""
        return f"{self.code}: {where}{self.detail}"


def _parse_number(token: str) -> float | None:
    t = token.replace("−", "-").replace("$", "").replace(",", "").rstrip("%").lstrip("+")
    try:
        return float(t)
    except ValueError:
        return None


def _supported(value: float, allowed: set[float]) -> bool:
    """A stated number is supported if it matches a fetched value at its stated precision."""
    return any(
        abs(value - a) <= 0.0051 or abs(round(a, 1) - value) < 1e-9 or abs(round(a) - value) < 1e-9
        for a in allowed
    )


def unsupported_numbers(text: str, allowed: set[float]) -> list[str]:
    bad = []
    for m in NUMBER.finditer(text):
        token = m.group(0)
        bare = token.strip("+-−$%").replace(",", "")
        if YEARISH.match(bare) and "%" not in token and "$" not in token:
            continue  # years such as 2026
        value = _parse_number(token)
        if value is None:
            continue
        if "%" not in token and "$" not in token and "." not in token and abs(value) <= 60:
            continue  # small counts: "5-day", "20 days", "two of three"
        if not _supported(value, allowed):
            bad.append(token)
    return bad


def check(report: Report, evidence: Evidence, requested: list[str]) -> list[Issue]:
    issues: list[Issue] = []
    requested_u = [s.upper() for s in requested]
    covered = {s.symbol.upper() for s in report.symbols}
    flagged = {u.symbol.upper() for u in report.unavailable}

    for sym in requested_u:
        if sym in evidence.quotes and sym not in covered:
            issues.append(Issue("missing_symbol", sym, "data was fetched but the brief omits it"))
        if sym not in evidence.quotes and sym not in flagged:
            issues.append(Issue("unflagged_unavailable", sym, "no data fetched; list it under unavailable"))
    for sym in covered:
        if sym not in requested_u:
            issues.append(Issue("unrequested_symbol", sym, "not in the requested list"))
        elif sym not in evidence.quotes:
            issues.append(Issue("no_data", sym, "brief covers a symbol with no fetched quote"))

    all_numbers: set[float] = set()
    for sym in evidence.quotes:
        all_numbers |= evidence.numbers_for(sym)

    for s in report.symbols:
        sym = s.symbol.upper()
        q = evidence.quotes.get(sym, {})
        allowed = evidence.numbers_for(sym)
        for kf in s.key_figures:
            actual = q.get(kf.metric)
            if actual is None or abs(float(actual) - kf.value) > 0.0051:
                issues.append(Issue("wrong_figure", sym, f"{kf.metric}={kf.value}, data says {actual}"))
        for token in unsupported_numbers(s.summary + " " + s.watch, allowed):
            issues.append(Issue("unsupported_number", sym, f"{token!r} is not in the fetched data"))
        known = evidence.news.get(sym, {})
        for nid in s.news_ids:
            if nid not in known:
                issues.append(Issue("bad_citation", sym, f"news id {nid!r} was not returned by get_news"))
        for field_name, text in (("summary", s.summary), ("watch", s.watch)):
            if m := ADVICE.search(text):
                issues.append(Issue("advice", sym, f"{field_name} contains {m.group(0)!r}"))

    for field_name, text in (("headline", report.headline), ("overview", report.overview)):
        if m := ADVICE.search(text):
            issues.append(Issue("advice", None, f"{field_name} contains {m.group(0)!r}"))
        for token in unsupported_numbers(text, all_numbers):
            issues.append(Issue("unsupported_number", None, f"{field_name}: {token!r}"))
    return issues
