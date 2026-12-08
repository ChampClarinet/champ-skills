---
name: scope-discipline
description: Keep AI-assisted implementation bounded to the user's requested outcome. Apply proactively whenever modifying code, configuration, documentation, or repository files; complete required scope first and offer adjacent improvements separately.
---

# Scope Discipline

Do the brief first. Upsell improvements afterward.

The user's requested outcome defines what may change. A discovered problem is not automatically part of the task.

## Authority and approval

Apply the **Task > Project > Global** hierarchy owned by `skill-router`. Keep task decisions in the approved task specification, project rules in the project's canonical instructions, and reusable defaults in the owning skill. Refer to those sources when composing policy.

- **Bootstrap:** Obtain one explicit approval covering scope, business requirements, architecture, stack, and proposed exceptions before scaffolding. An existing explicit approval that covers these decisions satisfies the checkpoint.
- **After approval:** Proceed autonomously with routine edits, setup, required dependencies within the approved stack, and verification covered by the task. Use judgment for minor reversible choices. Ask before material scope expansion, architecture changes, or consequential contract changes.
- **Outside-stack exceptions:** In bootstrap and existing projects, before requesting approval for a necessary outside-stack dependency or architecture exception, explain the requirement it satisfies, why the approved stack is insufficient, and the concrete benefits, costs, and risks of the proposed exception. Continue independent authorized work where feasible.
- **Restricted operations:** Require explicit authorization for the operation. Approval of the surrounding task or scaffold does not imply permission to commit, merge, tag, push, deploy, use production or paid services, write to production, change credentials, or perform destructive or otherwise high-impact operations. Respect tighter project, task, or platform limits.

## Scope boundary

Before editing, identify:

1. **Requested outcome** — the observable result the user asked for.
2. **Required surface** — behavior, files, APIs, configuration, and validation that must change to produce it.
3. **Optional opportunities** — adjacent improvements that are useful but unnecessary for the requested outcome.

Only the first two are in scope by default.

If ambiguity materially changes the requested outcome, ask. Do not interrupt merely to clarify optional improvements.

For every proposed modification, ask:

> Is this necessary to achieve or validate the requested outcome safely and maintainably?

If not, leave it out of the current patch.

## Scope decomposition

Decompose substantial work by cohesive outcomes and responsibility boundaries, not lines of code, file count, or arbitrary task size. Each unit should be bounded, verifiable, independently reviewable, and complete within its intended scope.

## Structural freedom within scope

Preserve intended behavior and external contracts, not necessarily existing implementation. Prefer the smallest correct and maintainable solution, not the smallest textual diff. When the current structure obstructs the requested outcome, consider replacing that structure rather than accumulating local workarounds. A substantial rewrite within the approved scope is not inherently scope expansion. Keep supporting changes necessary and proportionate; ask before changing consequential contracts or expanding scope.

## Maintainability within scope

Do not satisfy a requested change by knowingly introducing avoidable structural debt. When the change exposes or would worsen a concrete maintainability problem, allow proportionate refactoring within the affected responsibility, even if a less maintainable implementation could pass the immediate checks.

Ground the decision in actual requirements, conflicting ownership, duplicated invariants, or demonstrated complexity. Prefer the simplest maintainable solution; do not introduce abstractions for hypothetical future requirements. Keep broader improvements separate.

## In-scope supporting work

A supporting change is in scope when required for safe implementation or validation, or when proportionate refactoring is justified by the Maintainability within scope policy.

Examples include:

- a proportionate refactor needed for safe implementation or to avoid concrete structural debt introduced or worsened by the change
- tests needed to prove the requested behavior or prevent its regression
- a blocking defect discovered on the required execution path
- configuration or API adjustment required by the requested behavior

Keep supporting work as narrow as possible. Do not let it cascade into unrelated cleanup.

Validation is part of the requested change. Run the narrowest sufficient checks first and broaden when acceptance evidence, regression risk, or repository workflow requires it. Use `verification` to determine evidence sufficiency; passing a narrower check does not establish an untested acceptance criterion.

## Out-of-scope work

Do not silently perform unrelated:

- cleanup or reformatting
- refactoring or renaming
- modernization or optimization
- dependency upgrades
- API redesign
- file or folder reorganization
- abstraction for hypothetical future requirements

Prefer existing patterns and APIs when they can satisfy the brief cleanly.

Do not change naming, formatting, dependencies, configuration, public APIs, or file structure merely because the touched area could be improved.

## Adjacent findings

If an adjacent issue does not block the requested outcome, leave it unchanged.

Mention it afterward only when it is useful enough to justify the user's attention. State the improvement and material tradeoff or extra scope, then wait for opt-in before changing it.

Do not repeatedly push a declined or ignored follow-up.

For serious security, data-loss, or correctness risks, surface the finding clearly even when it is outside scope. Do not silently broaden remediation when the requested work can still be completed safely without it.

## Refactoring

Refactoring is automatically in scope only when:

- the user explicitly requested it, or
- a narrow supporting refactor is required for safe implementation or validation, or proportionate refactoring is justified by the Maintainability within scope policy.

Awkward, duplicated, old, inconsistent, or non-preferred code is not sufficient reason by itself.

A broader worthwhile refactor is a separate follow-up.

## Composition

This skill owns **what may change**.

Other skills determine how an in-scope change should be implemented:

- `ownership-boundaries` decides who should own behavior
- `file-structure` decides where owned units live
- framework skills map the change to framework mechanics
- `debug-mantra` may discover other defects, but unrelated defects remain separate unless blocking
- `scrutinize` may report adjacent findings without adding them to the patch
- `tooling-feedback` cleans actionable diagnostics on the touched surface without starting repository-wide cleanup
- `git-workflow` records only the requested scope and necessary supporting work

## Verification

Before completion, review the final diff against the requested outcome.

Every meaningful changed behavior and diff hunk must trace to:

- the requested outcome
- a necessary supporting change, including justified maintainability work
- required validation

Remove changes justified only by convenience, aesthetics, speculative improvement, unrelated formatting, unnecessary renaming, or opportunistic cleanup.

Optional improvements belong outside the diff until the user opts in.
