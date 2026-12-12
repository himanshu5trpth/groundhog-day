---
name: groundhog
description: Neurosymbolic 4R case-based incident learning. Segments failure traces, matches historical fixes, enforces Lesson Court semver/environment constraints, verifies pre/post receipts, compiles backtested PreventionRules, and retires stale rules. Use for /groundhog, recurring build/test/runtime errors, or incident postmortems.
---

# Groundhog Day (`/groundhog`)

> *Make new mistakes, not the same old ones.*

Groundhog Day stops agents and engineers from repeating yesterday's debugging loop. It turns raw failure traces into structured cases, checks candidate fixes through a symbolic **Lesson Court** before applying them, requires pre/post **VerificationReceipts** before promoting a fix, and compiles backtested **PreventionRules** with automatic relapse retirement.

## Quick Commands

- CLI: `groundhog demo`, `groundhog record "<trace>"`, `groundhog match "<trace>"`, `groundhog verify ...`, `groundhog lesson "<trace>"`, `groundhog replay`, `groundhog retire <rule_id>`, `groundhog export`, `groundhog mcp`
- Slash command: `/groundhog` (Claude Code, Antigravity) or `$groundhog` (Codex)
- Helper script: `python scripts/quick_triage.py`
- Worked examples: `references/worked-examples.md`

## 4R Workflow

1. **Retrieve (Oops Archive + Seen This Before)**: Segment trace into `(Symptom, Environment, ComponentVersion, TriggerHyperedge)` and retrieve analogous cases via weighted lexical + structural similarity.
2. **Reuse (Déjà Fix + Lesson Court)**: Evaluate `ApplicabilityCondition` and SemVer ranges against the target environment. Reject incompatible major-version remedies explicitly.
3. **Revise (Never Again — Verify & Lesson)**: Require non-zero-to-zero `VerificationReceipt` before promoting a remedy, then backtest a `PreventionRule` against positive and negative history (`precision >= 0.80`, `FPR <= 0.10`).
4. **Retain (Relapse Tracker)**: Track recurrence and false-alarm rates via `replay` and auto-retire stale rules.
