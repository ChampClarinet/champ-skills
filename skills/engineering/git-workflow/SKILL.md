---
name: git-workflow
description: Champ's Git Flow, literal Gitmoji Conventional Commits, and protected release gates. Use when working on branches, commits, Git hooks, versioning, or releases.
---

# Git Workflow

Repository-local explicit Git policy overrides these defaults. Otherwise use standard Git Flow with the branch and commit rules below.

## Hard invariants

- Authored commits use the literal Gitmoji shortcode mapped to the Conventional Commit type. Allow a generated merge message only with verified merge context.
- Keep commits logically scoped and independently reviewable/revertible.
- Never bypass repository Git hooks unless the user explicitly instructs bypassing them for that specific commit.
- Do not invent ticket or issue identifiers.
- Apply `scope-discipline` before performing Git or release operations that require explicit authorization.

## Branch model

When the repository does not explicitly require another branch model:

- `main` — main production branch
- `develop` — main development/integration branch
- `feature/*` — feature or planned enhancement branches
- `fix/*` — normal bug or issue fix branches
- `release/*` — release preparation from `develop`
- `hotfix/*` — urgent production fix branches
- `prod/<project>` — production lane only for an approved multi-project deployment

Follow standard Git Flow semantics for the rest of the lifecycle.

Normal feature and fix work branches from `develop`. Urgent production hotfixes branch from `main`.

Completed feature and fix work integrates through `develop`. Merge releases and hotfixes to the relevant production branch and back into `develop` and any affected active release branch. Use merge commits (`--no-ff`) by default. Squash, rebase, or a simplified flow needs an explicit override.

Protect configured production refs and release tags on the remote. Local hooks provide early feedback and permit controlled release merges under project policy.

Use short lowercase kebab-case suffixes when practical:

```text
feature/pet-sharing
feature/skill-v2
fix/account-overflow
hotfix/oauth-callback
```

Do not invent personal prefixes such as refactor/_ or chore/_ when the repository has not defined them.
Classify planned non-emergency work under feature/_. Classify defect or issue correction under fix/_.
## Commit format

Use this syntax. The scope is optional.

```text
<literal shortcode> <type>(<scope>): <short imperative subject>
```

Examples:

```text
:sparkles: feat(skills): add skill composition router
:bug: fix(ui): correct mobile layout overflow
:memo: docs(readme): update installation guide
:bookmark: release: prepare v1.2.0
```

Use short imperative subjects, normally under 100 characters, with no trailing period.

Choose the type based on intent. Use the shortcode mapping in the [release and hook reference](references/release.md#commit-message-gate). Release-preparation commits follow the same mapping as other authored commits.
Breaking changes are allowed only for `feat` or `fix` and must state the breaking change clearly.

## Commit boundaries

Prefer one logical task per commit.
Split unrelated changes even when they happen during the same working session.
Use a commit body when reviewers need the reason, tradeoff, migration detail, or other non-obvious context.
Ticket and issue references are optional. Include them only when supplied by the user, task context, branch name, or repository workflow.
Do not invent ticket numbers or issue IDs.

## Git hooks

Use staged-only formatting and lint in pre-commit, mapped Commitlint validation in commit-msg, and destination-ref validation in pre-push. Branch pushes require lint, types, and tests once per distinct outgoing SHA in a clean matching existing checkout. Reject non-fast-forward branch updates. Protected branch updates also require strictly increasing SemVer. Tag-only pushes skip branch gates. A hook must never create worktrees, switch branches, install dependencies, or rewrite working-tree files to obtain pre-push evidence.

Treat Git hooks as required validation, not obstacles to work around.
If a hook fails:

1. Read the complete failure.
2. Identify whether staged changes, the commit message, dependencies, configuration, or tooling caused it.
3. Fix the underlying in-scope problem.
4. Re-run relevant validation when useful.
5. Retry normally with hooks enabled.

If the failure cannot be fixed safely within scope, report the blocker.
Do not use `--no-verify`, `HUSKY=0`, hook deletion, `core.hooksPath` changes, or equivalent bypasses unless the user explicitly requested bypass for that specific commit.
Do not offer hook bypass as the normal fallback. A bypass instruction for one commit does not carry forward to later commits.

## Release workflow

Read the [release and hook reference](references/release.md) when bootstrapping Husky gates, resolving version or tag identity, or preparing a release. It holds the concrete examples, version and metadata contract, final-commit checks, and rollout authorization boundaries.

## Verification

Before publishing Git work, confirm:

- branch name and base follow repository policy or the default Git Flow above
- authored commit headers use the correct literal shortcode and mapped Conventional Commit type
- commits do not mix unrelated tasks
- required hooks and validation passed without hidden bypass
- release and hotfix integration preserves the repository's Git Flow
