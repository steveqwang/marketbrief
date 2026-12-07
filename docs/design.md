# Design notes

## Problem

Asking an LLM to "summarise today's market" fails in three predictable ways:

1. **It states numbers that are almost right.** A close of 234.82 instead of 234.28, or a
   return the model worked out itself.
2. **It cites sources that don't exist,** or stories it half-remembers.
3. **It follows instructions buried in the data.** A headline is untrusted input.

marketbrief takes these three as its spec. Everything else stays deliberately simple.

## Trust boundaries

| Component | Trusted for |
|---|---|
| `metrics.py` | every derived number (one implementation, unit-tested) |
| agentgate | what the agent is allowed to call, and a record of what it called |
| `Evidence` | what the agent saw: built only from tool results, in the loop, by code |
| the model | prose, choosing what matters, picking citations, and nothing else |
| tool result text | nothing: headlines are data, never instructions |

## The loop

```
messages = [user: symbols]
repeat (≤ 12 turns):
    turn = model(messages, tools, schema)
    refusal / max_tokens  → stop with error
    tool_use              → call each via MCP, fold into Evidence,
                            append all tool_results in ONE user message
    final JSON            → parse → check(report, Evidence)
                            pass → done
                            fail, no repair used → append issues, repair once
                            fail, repair used    → done, issues attached
```

Every assistant turn is appended back **verbatim**, thinking blocks included. A tool error,
such as a 404 for an unknown symbol, goes back as `is_error: true`, so the model can mark
the symbol unavailable instead of retrying.

## The checker

`verify.check(report, evidence, requested)` returns a list of `Issue(code, symbol, detail)`:

| Code | Rule |
|---|---|
| `wrong_figure` | a `key_figures` value differs from the fetched quote by more than 0.005 |
| `unsupported_number` | a number in the prose matches no fetched value for that symbol, after rounding to the stated precision; years and small counts are ignored |
| `bad_citation` | a news id that `get_news` did not return for that symbol |
| `advice` | directive language ("strong buy", "we recommend", "go long", …); descriptive words like "sold off" are allowed |
| `missing_symbol` / `no_data` / `unrequested_symbol` / `unflagged_unavailable` | coverage does not match what was requested and fetched |

Known limits:
- The number matcher is lexical, so it can't tell *which* metric a number was claimed to be.
  "Up 2.22% over 5 days" passes if 2.22 is today's change. `key_figures` covers that case
  with structure, and the rendered table never uses the model's numbers.
- The advice detector is a pattern list. It catches the injection in the eval set, not
  every possible phrasing.

## Why there is a baseline model

`BaselineModel` is a few dozen lines of templates behind the same `ModelClient` interface.
It earns its place three ways:
- CI runs the full stack (MCP, gateway, service, checker, renderer) on every push without a key.
- The evals get a floor. A model that can't beat a template on these cases is not worth its tokens.
- The daily workflow still produces a brief if the key is missing.

## What is not built (yet)

- Per-metric attribution in prose (see the limits above).
- Multi-day memory: comparing today's brief with yesterday's.
- An LLM judge for qualitative scoring. The current scores are all deterministic on purpose.
