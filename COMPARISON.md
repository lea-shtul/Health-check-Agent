# CodeHealth: LangGraph vs Claude Agent SDK

## Finding: score line written before the calculation (before fix)

With the original report template (section 6), the `**Score:**` line came first and the `## Score calculation` line came last. All runs below are on `examples/sick-project`, with the same model and prompt. The expected score is 46/100 (D).

### SDK runs

| Run | All 5 named | Build passed | `**Score:**` line | Own arithmetic | Report format | Duration | Input tokens (cached) | Output tokens | Tool calls | Cost |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | yes | yes | **51** (D) | 46 | not clean: a "Correction" line after the report | 31.7 s | 107,061 (not recorded) | 1,568 | 9 | $0.0824 |
| 2 | yes | yes | 46 (D) | 46 | clean | 34.1 s | 109,735 (106,332) | 1,639 | 9 | $0.0357 |
| 3 | yes* | yes | **51** (D) | 46 | not clean: README finding misplaced, report says it is inconsistent | 28.0 s | 70,049 (50,845) | 1,491 | 9 | $0.0681 |

\*In run 3, Medium said "None.", and a stray Low bullet said the missing README "is listed under Medium below". The −8 for the README was still in the arithmetic.

### LangGraph runs

| Run | All 5 named | Build passed | `**Score:**` line | Own arithmetic | Report format | Duration | Input tokens (cached) | Output tokens | Tool calls |
|---|---|---|---|---|---|---|---|---|---|
| 1 | yes | yes | 46 (D) | 46 | clean (title was "current project directory", before the `build_task` fix) | 14.9 s | 15,730 (0) | 1,403 | 8 |
| 2 | yes | yes | 46 (D) | 46 | clean (same title issue) | 16.8 s | 16,068 (0) | 1,483 | 8 |
| 3 | yes | yes | 46 (D) | 46 | clean | not recorded | not recorded | not recorded | 8 |
| 4 | yes | yes | 46 (D) | 46 | clean | 18.5 s | 16,112 (0) | 1,343 | 8 |

Run 1 used the 69-line version of `generate_inventory_report`. The later runs used the 77-line version.

### Likely cause

The template puts `**Score:**` at the top, so the model must write a number before it has listed the findings and done the arithmetic at the bottom. In SDK runs 1 and 3, the model guessed 51 up front. It then reached 46 in the calculation and "corrected" itself in the text, which broke the report format. LangGraph's runs got it right every time with the same prompt, but the template invites this mistake in either engine.

**Fix applied:** the template now puts `## Score calculation` before the `**Score:**` line, and the working rules say the Score line must equal the result of the calculation. The results after the fix are below.

## After the fix: score calculation before the score line

Three runs per engine on `examples/sick-project`, with the new template.

### SDK runs

| Run | `**Score:**` line | Own arithmetic | All 5 named | Build passed | Report format | Duration | Input tokens (cached) | Output tokens | Tool calls | Cost |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 46 (D) | 46 | yes | yes | clean | 20.4 s | 68,668 (49,368) | 1,425 | 9 | $0.0676 |
| 2 | 46 (D) | 46 | yes | yes | clean | 20.5 s | 70,455 (67,588) | 1,475 | 9 | $0.0288 |
| 3 | 46 (D) | 46 | yes | yes | clean | 20.5 s | 87,599 (84,524) | 1,503 | 9 | $0.0313 |

### LangGraph runs

| Run | `**Score:**` line | Own arithmetic | All 5 named | Build passed | Report format | Duration | Input tokens (cached) | Output tokens | Tool calls |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 46 (D) | 46 | yes | yes | clean | 14.0 s | 16,531 (0) | 1,398 | 8 |
| 2 | 46 (D) | 46 | yes | yes | clean | 15.3 s | 16,531 (0) | 1,337 | 8 |
| 3 | 46 (D) | 46 | yes | yes | clean | 15.0 s | 16,531 (0) | 1,365 | 8 |

With the calculation first, the score line matched the arithmetic in all 6 runs, and every report followed the template.
