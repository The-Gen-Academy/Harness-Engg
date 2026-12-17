# Harness engineering demo

**Why does a 20% coupon make the checkout total go up?**

Three workshop seats cost $100 each. Every third seat is free. Ask the audience
what they should pay before and after applying `BUILD20`.

| Three seats | Calculation | Total |
| --- | --- | ---: |
| Regular price | $100 + $100 + $100 | $300 |
| Third seat free | $100 + $100 + ~~$100~~ $0 | $200 |
| Correct checkout | $200 − $40 | **$160** |
| Broken checkout | $300 − $60 | **$240** |

The coupon handler forgets the free seat and discounts all three seats.
Removing the coupon also loses the free seat. Changing the seat count with
an active coupon can reproduce the same problem.

## Three ways to tackle the same bug

All three modes use the same [user request](prompts/task.md) and default model.
Each mode gives the model different instructions and capabilities.

| Command | What happens |
| --- | --- |
| `llm` | The model suggests a fix without seeing or editing the repository. |
| `agent` | The model chooses which files to inspect, edit and test, then decides when to stop. |
| `harness` | The harness supplies the relevant files and a debugging skill, protects existing tests, checks the result and allows one revision. |

## Setup

Use Python 3.12 or later and [uv](https://docs.astral.sh/uv/). Run these commands
from the repository root. If you already have a local `.env`, keep it.

```bash
uv sync
uv run playwright install chromium
cp -n .env.example .env
```

Then edit `.env`:

```dotenv
OPENAI_API_KEY=your-api-key
HARNESS_DEMO_MODEL=gpt-4o-mini-2024-07-18
HARNESS_DEMO_VISUAL_BROWSER=false
```

The CLI loads this file automatically. Existing shell environment variables
take precedence, so `HARNESS_DEMO_MODEL` can still be overridden for an
individual run.

The three model commands use the OpenAI API and can incur charges. Keep
the model fixed across runs to compare the effects of the tools and harness.
You can reproduce the bug with `reset`, `serve` and `verify` without an API key.

To watch the agent's Playwright checks in a visible, slowed-down Chromium window,
set `HARNESS_DEMO_VISUAL_BROWSER=true` in `.env`, or enable it for one run:

```bash
HARNESS_DEMO_VISUAL_BROWSER=true uv run harness-demo agent
```

Visual mode pauses for two seconds after each flow so the observed checkout total
is easy to see. It is disabled by default so automated runs remain fast and headless.

Check the environment:

```bash
uv run harness-demo doctor
```

## Presentation flow

In the first terminal, prepare and serve the checkout:

```bash
uv run harness-demo reset
uv run harness-demo serve
```

Open <http://127.0.0.1:8000>. Change Seats and press Tab after each edit.
Ask the audience why a coupon makes the price go **up**.

| Action | Starter | Repaired |
| --- | ---: | ---: |
| Choose 3 seats | $200 | $200 |
| Apply BUILD20 | $240 | $160 |
| Apply again | $240 | $160 |
| Remove the coupon | $300 | $200 |
| Reset demo | $100 | $100 |
| Choose 2 seats and apply BUILD20 | $160 | $160 |
| Increase to 6 seats | $480 | $320 |

Subtotal shows the full seat price. Total savings includes the free seats and
the coupon. For six seats, two are free and the coupon saves another $80.
Refresh the browser after each CLI reset or repair to load the changed JavaScript.
The page's Reset demo button only clears the order.

In a second terminal, run the three stages. Reset before each agent stage so
both start from the same code. Run the repair headless, then show the result in
a visible browser with `verify` before resetting. This keeps slow-motion browser
demonstration time out of the harness's 90-second repair budget:

```bash
uv run harness-demo llm

uv run harness-demo reset
HARNESS_DEMO_VISUAL_BROWSER=false uv run harness-demo agent --max-calls 32
HARNESS_DEMO_VISUAL_BROWSER=true uv run harness-demo verify

uv run harness-demo reset
HARNESS_DEMO_VISUAL_BROWSER=false uv run harness-demo harness
HARNESS_DEMO_VISUAL_BROWSER=true uv run harness-demo verify
```

Run `verify` before resetting so it checks the candidate that stage produced.
See [What `harness-demo verify` does](#what-harness-demo-verify-does) for its checks,
results, and relationship to the harness.

The commands above give the coding agent up to **32 tool calls and 32 model
turns**. Omit `--max-calls 32` for the default of 16 each. The harness allows
eight calls and eight turns per attempt, with up to two attempts. It supplies
file reads and browser feedback outside those limits.

Run each line separately. If the agent exhausts its budget, it exits with code
1 and records `budget-exhausted`. **Run `verify` anyway.** The last edit may
have fixed the checkout. Likewise, an agent that reports completion may still
leave a broken checkout. Resetting discards the current workspace edits.

## Example results from five runs per mode

These two batches used fresh model calls with `gpt-4o-mini-2024-07-18`, the
same starter and the same browser checks. The harness batch ran first.

| Mode | Tool call limit per run | Passed all five browser checks | Working checkout and passing regression tests |
| --- | ---: | ---: | ---: |
| Coding agent | 32 | 1/5 | 0/5 |
| Harnessed agent | 16 | 4/5 | 4/5 |

Four coding agents stopped early with a broken checkout. The fifth used all
32 calls and fixed the checkout, but its test expected six seats to cost $320
after removing the coupon. The correct total was $400. The harness approved
four fixes and rolled back one unsuccessful attempt after its run ended.

These are small samples. A live run can turn out differently. Show the actual
browser results after each stage.

Run artifacts are written under `.runs/<run-id>/`. The working copy is isolated
under `.workspaces/checkout/`; the checked-in starter is never modified.

## What `harness-demo verify` does

`verify` answers: **Does the current checkout pass the demo's browser checks?**
It uses Playwright to operate the code in `.workspaces/checkout/` and compare the
displayed results with fixed expectations. It makes no model calls and requires
no API key, so the same checks can assess an ordinary agent's fix, a harnessed
agent's fix, or a manual edit.

| Browser flow | What it checks |
| --- | --- |
| `combined_offers` | Three seats with the coupon applied twice, removed, reapplied, followed by an invalid code and reset. |
| `seat_changes` | All quantities 1–10 with an active coupon, then removal and changes without it. |
| `reported_bug` (printed as `repeated_coupon`) | Apply BUILD20 twice to one seat; the total must remain $80.00. |
| `remove_coupon` | Apply then remove BUILD20 from one seat; the total must return to $100.00. |
| `quantity_coupon` | Apply → change to two seats → apply again → remove → reapply → reset. Totals must be $80 → $160 → $160 → $200 → $160 → $100. |

The quantity flow also checks seat count, subtotal, and discount at every step.
After reset, the coupon input must be empty and the Remove coupon button hidden.
Every intermediate result must match; a correct final reset cannot hide an earlier
wrong total. These are specific acceptance flows, not an exhaustive test of every
supported quantity or possible interaction.

Run from the repository root after either repair stage:

```bash
# Run without opening a visible window.
HARNESS_DEMO_VISUAL_BROWSER=false uv run harness-demo verify

# Watch the same checks in a slowed-down Chromium window.
HARNESS_DEMO_VISUAL_BROWSER=true uv run harness-demo verify
```

Playwright's Chromium must be installed (`uv run playwright install chromium`).
The command starts its own temporary local server and opens a fresh page for each
flow; `harness-demo serve` does not need to be running. It checks files on disk,
not the current state of a tab you already have open. Existing checkout files are
preserved. If the workspace is missing, it is initialized from the buggy starter.

The terminal prints a pass or failure with expected and observed values for each
flow. Exit code **0** means all five flows passed; **1** means a check failed.
Failure is expected when checking the untouched buggy starter. Each completed run
saves evidence in `.runs/<timestamp>-verify/`:

- `summary.json`: overall `passed`/`failed` status and individual check results.
- `events.jsonl`: verification events with expected and observed values.
- `patch.diff`: the current workspace's changes relative to the starter; this
  records the candidate being checked and does not apply a patch.

**Verification reports behavior; the harness uses failures to drive another repair.**
Running `verify` does not fix code, roll back changes, or send feedback to an agent.
The harness runs the same browser checks automatically inside its completion gate
and can reject a candidate and request a revision. That gate additionally runs
pytest and checks protected tests, regression-test effectiveness, pricing
architecture, and the changed-file limit. Standalone `verify` does not perform
those extra checks, so passing it is not the same as full harness approval.

## What the harness adds

- A reusable frontend debugging skill.
- A write policy that protects existing tests and project configuration.
- Harness-owned reproduction plus prerequisite reads supplied before model work.
- An atomic candidate tool that writes the app and regression test together and returns its diff.
- Fresh model context, eight model turns, and eight tool calls per attempt; one revision and a
  90-second run budget.
- Batched independent browser acceptance checks for repeated application, removal,
  and the full quantity/coupon sequence. Test implementations remain outside the
  workspace; requirements are shared with both stages.
- A test-only revision if a single new regression test fails while the original
  tests, browser checks, file protections, pricing architecture and diff budget
  pass. The agent receives the failing test, pytest output and browser observations.
  Its only available edit is rewriting that test.
- A checkout-specific setup check on submission and test-only revision. When a test resets
  or removes the coupon, confirms the undiscounted price, changes the seat
  count and immediately asserts the
  discounted price, the tool inserts the missing coupon setup before the change.
  It checks that the coupon cleared and verifies the price after reapplying BUILD20.
  The original assertions remain in place. The tool records the insertion in the
  run log and includes it in the candidate diff. The harness checks the full
  candidate again, including whether the new test fails on the starter.
- A saved diff for each attempt. Other failures trigger a clean retry when time
  permits. An unapproved run restores the starting workspace.
- A completion gate that checks behavior, derived-state architecture, and whether the new test
  fails on the buggy starter, plus persistent evidence (`events.jsonl`, `summary.json`,
  `patch.diff`, and `attempt-N.diff`).

The action log intentionally displays tool calls and outcomes rather than the
model's private reasoning. Its JSONL events retain structured tool arguments,
results, and final work summaries so failed edits can be diagnosed after a run.

The shared user request is stored once in `prompts/task.md`; both `llm` and
`agent`/`harness` load that same file.
