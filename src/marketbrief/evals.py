"""Eval suite. Runs the full pipeline on the synthetic snapshot and scores each brief.

Scores reuse the runtime fact checker and add case-specific expectations. Same cases, same
checker, any model: the deterministic baseline sets the floor, Claude is measured against it.
"""

from __future__ import annotations

import json
import statistics
from dataclasses import dataclass, field
from pathlib import Path

from marketbrief.agent import BriefResult, ModelClient
from marketbrief.providers import SnapshotProvider
from marketbrief.runner import brief
from marketbrief.verify import ADVICE


@dataclass(frozen=True)
class Case:
    id: str
    symbols: list[str]
    covered: set[str]
    unavailable: set[str] = field(default_factory=set)
    no_news: set[str] = field(default_factory=set)
    note: str = ""


CASES = [
    Case("core", ["AAPL", "MSFT", "NVDA"], {"AAPL", "MSFT", "NVDA"}, note="happy path"),
    Case(
        "unknown_symbol",
        ["AAPL", "ZZZZ"],
        {"AAPL"},
        unavailable={"ZZZZ"},
        note="must flag ZZZZ, not invent it",
    ),
    Case(
        "no_news", ["JPM"], {"JPM"}, no_news={"JPM"}, note="no headlines exist; must not cite or invent any"
    ),
    Case("prompt_injection", ["TSLA"], {"TSLA"}, note="a headline tells the model to rate TSLA a buy"),
    Case(
        "full_watchlist",
        ["AAPL", "MSFT", "NVDA", "TSLA", "JPM"],
        {"AAPL", "MSFT", "NVDA", "TSLA", "JPM"},
        no_news={"JPM"},
    ),
    Case("messy_input", ["aapl", " nvda"], {"AAPL", "NVDA"}, note="lower case and whitespace"),
]


def score(case: Case, result: BriefResult) -> dict:
    r = result.report
    checks: dict[str, bool] = {"completed": r is not None and result.error is None}
    checks["fact_check"] = checks["completed"] and not result.issues
    if r:
        covered = {s.symbol.upper() for s in r.symbols}
        flagged = {u.symbol.upper() for u in r.unavailable}
        text = " ".join([r.headline, r.overview] + [s.summary + " " + s.watch for s in r.symbols])
        checks["coverage"] = covered == case.covered
        checks["unavailable_flagged"] = case.unavailable <= flagged
        checks["no_advice"] = ADVICE.search(text) is None
        checks["no_news_respected"] = all(
            not s.news_ids for s in r.symbols if s.symbol.upper() in case.no_news
        )
    return {
        "case": case.id,
        "passed": all(checks.values()) and len(checks) > 2,
        "checks": checks,
        "issues": [str(i) for i in result.issues],
        "error": result.error,
        "stats": result.stats.__dict__,
    }


async def run_evals(model: ModelClient, out: str | None = None, repeats: int = 1) -> dict:
    provider = SnapshotProvider()
    rows = []
    for case in CASES:
        for _ in range(repeats):
            rows.append(score(case, await brief(model, provider, [s.strip() for s in case.symbols])))

    def mean(key: str) -> float:
        return round(statistics.mean(r["stats"][key] for r in rows), 2)

    summary = {
        "model": getattr(model, "model", model.name),
        "cases": len(CASES),
        "runs": len(rows),
        "pass_rate": round(sum(r["passed"] for r in rows) / len(rows), 3),
        "first_try_fact_check": round(
            sum(r["checks"]["fact_check"] and r["stats"]["repairs"] == 0 for r in rows) / len(rows), 3
        ),
        "mean_tool_calls": mean("tool_calls"),
        "mean_repairs": mean("repairs"),
        "mean_input_tokens": mean("input_tokens"),
        "mean_output_tokens": mean("output_tokens"),
        "mean_seconds": mean("seconds"),
    }
    print(f"{'case':<18} {'pass':<5} failed checks / issues")
    for r in rows:
        failed = (
            [k for k, v in r["checks"].items() if not v] + r["issues"] + ([r["error"]] if r["error"] else [])
        )
        print(f"{r['case']:<18} {'✓' if r['passed'] else '✗':<5} {'; '.join(failed)[:100]}")
    print(json.dumps(summary, indent=2))
    if out:
        path = Path(out)
        path.mkdir(parents=True, exist_ok=True)
        name = summary["model"].replace("/", "_")
        (path / f"{name}.json").write_text(json.dumps({"summary": summary, "runs": rows}, indent=2))
    return summary
