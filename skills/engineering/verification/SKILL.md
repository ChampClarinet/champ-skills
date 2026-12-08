---
name: verification
description: Select sufficient evidence for acceptance criteria and report actual verification coverage. Apply to implementation changes; distinguish static checks, behavioral tests, runtime evidence, and unverified outcomes.
---

# Verification

Passing checks does not imply passing acceptance criteria.

## Hard policies

- Identify the observable acceptance criteria and material regression risks before selecting checks.
- Use the cheapest sufficient evidence, not merely the cheapest available check. Broaden verification when narrower evidence cannot support the claim.
- Never substitute lint, typecheck, build success, or mocked behavior for evidence of actual behavior when that behavior is material to acceptance.
- Preserve test integrity. Do not weaken assertions, mock away the relevant failure path, skip failing checks, or change expected results merely to obtain green tests. Change expectations only when justified by the intended contract.
- Distinguish passed, failed, and unverified criteria. Never claim a fix or feature is verified when required evidence is missing.

## Acceptance grounding

Derive observable acceptance criteria from approved requirements, authoritative contracts, and established project-specific invariants. Distinguish confirmed requirements, reasonable inferences, and unresolved assumptions.

- Design test cases independently of the implementation under test. Do not use newly written implementation as the sole authority for expected behavior.
- For a bug fix, capture the original failure with a failing regression check before changing behavior when feasible. Prefer test-first for clear behavior and adapt the order when discovery is needed. Verify the original failure path after the fix.
- Agents may derive additional test cases and decide minor technical details within approved scope, but must not invent consequential business rules or silently redefine acceptance criteria. When a role’s permission is explicitly undecided, ask the decision owner before assigning that role either access or denial in implementation or tests.
- Investigate relevant authoritative sources when intent is unclear. If material ambiguity remains, use agent-orchestration for human clarification before consequential implementation or acceptance. Do not require approval for routine technical decisions that preserve intended behavior.

## Select evidence

Choose checks according to the claim and risk, not a mandatory test pyramid:

- Static inspection and tooling for source-level properties.
- Unit tests for isolated logic.
- Contract or integration checks for boundaries, serialization, persistence, and interactions.
- Targeted runtime or end-to-end checks when actual execution or user behavior is material.
- Relevant regression checks for affected existing behavior.

Use existing project tooling and repository-required checks. Add or update automated tests when needed for sufficient evidence or durable regression protection. Do not mandate new infrastructure, exhaustive suites, or artifacts for every task.

Treat coverage as a risk signal. Low coverage is advisory by default. Block on a failed test or an explicit project or critical-module coverage threshold. Choose thresholds from the risks and existing project policy. Avoid a universal percentage and tests that only pad coverage.

## Progressive verification

Separate implementation feedback, task acceptance, and mandatory workflow gates.

- During implementation, run the narrowest sufficient checks for the current change. Do not run the full project check, test suite, build, or independent review after every edit or agent turn by default.
- For documentation or non-behavioral edits, inspect the diff and applicable syntax, links, or formatting. For isolated behavior changes, prefer affected tests and relevant static checks. For shared contracts, cross-module changes, dependencies, or uncertain impact, broaden to the relevant integration and project-wide checks as needed.
- At task completion, cover the acceptance criteria and material regression risks using accumulated valid evidence plus any missing checks. Completion alone is not a reason to run every available check.
- Reuse observed passing results when the relevant source, dependencies, configuration, environment, and test inputs remain unchanged and the evidence still supports the claim. Recheck affected criteria after changes or failures; broaden when impact is uncertain. Do not rerun unchanged checks solely because another skill activates, an agent hands off, or a new turn begins.
- Use a full suite or build when narrower evidence is insufficient, impact cannot be bounded reliably, or the task or repository requires it. Do not defer evidence necessary for current acceptance to a future gate.
- Preserve mandatory project checks, pre-commit, pre-push, CI, and release gates. Run them at their required boundaries under the owning workflow; incremental evidence does not waive them.

Report concise check results and material gaps. Do not create a verification matrix, separate report, or additional agent session for routine changes unless needed by risk or explicit requirements.

## Release and recovery evidence

- Tie build and quality evidence to the exact verified revision. Record the immutable artifact or deployment identity and the expected version before changing traffic. Use `git-workflow` for version and tag rules.
- Verify actual readiness, running artifact identity, and observed application version for the intended target. Probe the serving route as well as platform or container status when traffic can be routed independently.
- After recovery, repeat those checks against the prior known-good identity. An accepted rollback command is evidence of an attempt. If readiness or identity cannot be confirmed, report recovery as unverified with the last known state.
- Distinguish **Implemented**, **Verified**, and **Released**. Record static, local runtime, and hosted evidence at the level observed. Inaccessible hosted settings, identities, or endpoints leave their associated criteria unverified.

## Completion

Inspect actual results, including failures. Report what was checked, the result, and material limitations. If required verification is unavailable, use the strongest available alternative without claiming equivalent coverage. Report implementation separately from verification; mark affected criteria unverified and identify the remaining check. Do not declare full completion while required criteria remain unresolved.

## Composition

This skill owns general acceptance evidence and verification sufficiency. Scope-discipline owns the allowed change surface; debug-mantra owns failure diagnosis; visual-verification owns rendered evidence; tooling-feedback owns diagnostics; agent-orchestration owns independent verification and escalation. Review modes remain optional according to intent and risk.
