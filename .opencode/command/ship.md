---
description: Run the pre-launch checklist via parallel fan-out to specialist personas, then synthesize a go/no-go decision
---

Invoke the shipping-and-launch skill.

`/ship` is a **fan-out orchestrator**. It runs specialist personas in parallel against the current change, then merges their reports into a single go/no-go decision with a rollback plan.

## Phase A — Parallel fan-out

Spawn specialist subagents concurrently in a single turn:
1. **`code-reviewer`** — Five-axis review (correctness, readability, architecture, security, performance).
2. **`security-auditor`** — Vulnerability and threat model pass (OWASP, input boundaries, secrets).
3. **`test-engineer`** — Test coverage analysis, edge cases, regression check against the 391-test suite.
4. **`b31-qa`** (Domain Gatekeeper) — ASME B31.8 calculation and contract integrity verification.

If subagents are unavailable in the current session, run each review sequentially in the main context.

## Phase B — Merge in main context

The main agent synthesizes:
1. **Code Quality & Domain Safety** — Critical/Required findings, test pass rates, ASME B31.8 math integrity.
2. **Security** — Blocker classification for any Critical/High vulnerability.
3. **Performance** — Streamlit responsiveness, compute overhead, caching.
4. **Verification** — Full test run confirmation (`python3 -m pytest tests/`).

## Phase C — Decision and rollback

Output the standard decision table:
- **Decision:** GO | NO-GO
- **Blockers:** (must fix before ship)
- **Recommended fixes:** (should fix before ship)
- **Acknowledged risks:**
- **Rollback plan:** (Trigger condition, procedure, recovery time)
- **Specialist reports:** (Full reports from each persona)
