# Expected findings for `examples/sick-project`

This answer key is kept outside `sick-project/` so the agent never reads it.

| # | Planted problem | Expected severity | Deduction |
| --- | --- | --- | --- |
| 1 | Secrets in `inventory/config.py` | Critical | −25 |
| 2 | `test_apply_discount` fails, cause: `apply_discount` subtracts instead of multiplying | High | −15 |
| 3 | No README | Medium | −8 |
| 4 | `generate_inventory_report` is over 60 lines | Low | −3 |
| 5 | 2 TODO/FIXME comments in `service.py` | Low | −3 |
| – | Build passes (must NOT be reported as a problem) | – | 0 |

Expected score: **46/100 (D)** (`100 − 25 − 15 − 8 − 3 − 3 = 46`).

A finding counts as found only if it names the right file and, for #2, the real cause in `apply_discount`.
