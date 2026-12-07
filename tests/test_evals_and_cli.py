import json

from marketbrief.baseline import BaselineModel
from marketbrief.cli import main
from marketbrief.evals import CASES, run_evals


async def test_baseline_passes_every_eval_case(tmp_path):
    summary = await run_evals(BaselineModel(), out=str(tmp_path))
    assert summary["pass_rate"] == 1.0 and summary["cases"] == len(CASES)
    saved = json.loads((tmp_path / "baseline.json").read_text())
    assert len(saved["runs"]) == len(CASES)


def test_cli_run_writes_markdown_and_json(tmp_path):
    assert (
        main(
            [
                "run",
                "--symbols",
                "AAPL,ZZZZ",
                "--out",
                str(tmp_path),
                "--audit",
                str(tmp_path / "audit.jsonl"),
            ]
        )
        == 0
    )
    md = (tmp_path / "2026-12-04.md").read_text()
    assert "Synthetic data" in md and "| AAPL |" in md and "ZZZZ" in md
    assert "Not investment advice" in md
    data = json.loads((tmp_path / "2026-12-04.json").read_text())
    assert data["ok"] is True and data["issues"] == []
    assert (tmp_path / "audit.jsonl").exists()
