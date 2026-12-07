"""marketbrief run | eval."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import sys
from pathlib import Path

from marketbrief.providers import get_provider
from marketbrief.report import render_markdown
from marketbrief.runner import brief, result_to_json

DEFAULT_SYMBOLS = "AAPL,MSFT,NVDA,TSLA,JPM"


def make_model(name: str, model_id: str, effort: str):
    if name == "baseline":
        from marketbrief.baseline import BaselineModel

        return BaselineModel()
    if name == "claude":
        from marketbrief.agent import AnthropicModel

        return AnthropicModel(model=model_id, effort=effort)
    raise SystemExit(f"unknown model {name!r}")


def _add_model_args(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--model",
        choices=["baseline", "claude"],
        default="baseline",
        help="baseline: deterministic template, no API key. claude: Messages API.",
    )
    p.add_argument("--model-id", default="claude-opus-5-5")
    p.add_argument("--effort", default="high", choices=["low", "medium", "high", "xhigh", "max"])


async def _run(args: argparse.Namespace) -> int:
    provider = get_provider(args.provider)
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    model = make_model(args.model, args.model_id, args.effort)
    result = await brief(model, provider, symbols, audit_path=args.audit)

    synthetic = bool(getattr(provider, "synthetic", False))
    as_of = getattr(provider, "as_of", None) or dt.date.today().isoformat()
    if result.report:
        md = render_markdown(
            result.report, result.evidence, title=f"Market brief · {as_of}", synthetic=synthetic
        )
    else:
        md = f"# Market brief · {as_of}\n\nNo brief: {result.error}\n"
    if result.issues:
        md += "\n<details><summary>Fact-check issues</summary>\n\n"
        md += "\n".join(f"- {i}" for i in result.issues) + "\n\n</details>\n"

    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{as_of}.md").write_text(md, encoding="utf-8")
        (out / f"{as_of}.json").write_text(result_to_json(result), encoding="utf-8")
        print(f"wrote {out / f'{as_of}.md'}", file=sys.stderr)
    else:
        print(md)
    s = result.stats
    print(
        f"[{model.name}] ok={result.ok} turns={s.model_turns} tool_calls={s.tool_calls} "
        f"repairs={s.repairs} tokens={s.input_tokens}+{s.output_tokens} {s.seconds}s",
        file=sys.stderr,
    )
    return 0 if result.ok else 1


async def _eval(args: argparse.Namespace) -> int:
    from marketbrief.evals import run_evals

    model = make_model(args.model, args.model_id, args.effort)
    summary = await run_evals(model, out=args.out, repeats=args.repeats)
    return 0 if summary["pass_rate"] >= args.min_pass_rate else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="marketbrief", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    run = sub.add_parser("run", help="write one brief")
    run.add_argument("--symbols", default=DEFAULT_SYMBOLS)
    run.add_argument("--provider", choices=["snapshot", "live"], default="snapshot")
    run.add_argument("--out", help="directory for <date>.md and <date>.json (default: stdout)")
    run.add_argument("--audit", help="append agentgate audit events (JSONL) here")
    _add_model_args(run)

    ev = sub.add_parser("eval", help="run the eval suite on the synthetic snapshot")
    ev.add_argument("--out", default="evals/results")
    ev.add_argument("--repeats", type=int, default=1)
    ev.add_argument("--min-pass-rate", type=float, default=1.0)
    _add_model_args(ev)

    args = parser.parse_args(argv)
    return asyncio.run(_run(args) if args.cmd == "run" else _eval(args))


if __name__ == "__main__":
    raise SystemExit(main())
