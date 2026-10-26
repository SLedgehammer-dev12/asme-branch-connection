---
description: Simplify code for clarity and maintainability — reduce complexity without changing behavior
---

Invoke the code-simplification skill.

Simplify recently changed code while preserving exact behavior:
1. Read AGENTS.md and study project conventions.
2. Understand code purpose and test coverage before touching it.
3. Scan for simplification: deep nesting → guard clauses, dead code removal, shared helpers.
4. Apply simplifications incrementally and run `pytest tests/` after each step.
5. **CRITICAL ASME RULE:** Never simplify or rewrite ASME B31.8 engineering formulas (Barlow, Area Replacement, Hot Tap) in engine.py without b31-engineer validation.
