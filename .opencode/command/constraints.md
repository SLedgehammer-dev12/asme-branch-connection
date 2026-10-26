---
description: Define and enforce this project's quality bar — interview, sane defaults, CONSTRAINTS.md
---

Invoke the constraint-driven-development skill.

1. **Detect first.** Read pyproject.toml, pytest configs, existing tests, git history.
2. **Write/Check CONSTRAINTS.md** at repo root with a Floor section (zero test regressions on 391 tests, ASME B31.8 formula integrity).
3. **Place each check by cost.** Types/syntax in loop, tests at task end, full audit before release.
4. **Sub-commands:**
   - `/constraints check` — run current constraints against this branch
   - `/constraints guard` — check diff for lowered thresholds or skipped tests
   - `/constraints ratchet` — record current passing counts as permanent floor
