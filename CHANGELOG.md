# Changelog

## [Unreleased]

## [2.2.0] - 2026-12-08

### Added

- Add bootstrap intake and a Next.js App Router recipe covering project layout, Bun, linting, formatting, types, tests, and local quality gates.
- Add Git release, version identity, configuration, Docker, and Vercel references, with a shared verified Git source snapshot.
- Add evaluation fixtures and retained results for bootstrap, release gates, deployment simulations, and agent behavior.

### Changed

- Route project bootstrap through scoped approval and preferred-stack guidance, including trade-offs for necessary outside-stack exceptions.
- Extend Git workflow, scoped autonomy, resource planning, release evidence, and progressive verification guidance.
- Make AGENTS.md the repository instruction source and update the Claude and README guidance.
- Record production acceptance limitations in the [Pass 6 report](evals/results/2026-12-03-pass-6.md) and [Pass 6.1 report](evals/results/2026-12-04-pass-6-1.md). ESLint parity remains blocked, E21 failed, and hosted enforcement and project-lane release ordering remain unverified.

### Fixed

- Correct numeric SemVer prerelease comparison and TypeScript ambient type setup.
- Require exact committed source identity for both deployment adapters and preserve final-merge release evidence.

## [2.1.0] - 2026-11-27

### Added

- Add design skills for landing pages, visual refinement, chart selection, dashboard design, and data visualization review, with intent-based routing for UI work.
- Add `show-me` for choosing useful visual explanations, and `visual-verification` for checking rendered UI when appearance matters to acceptance.
- Add `verification` to ground acceptance criteria in authoritative requirements, select sufficient evidence, and distinguish verified outcomes from unverified claims.
- Add manual agent behavior evaluation cases and a protocol for recording baseline and candidate results.

### Improved

- Apply risk-based planning, bounded execution, meaningful checkpoints, and cut-loss and escalation guidance through `agent-orchestration` and `skill-router`.
- Track context and source authority across handoffs and resumptions, including a proportionate pre-execution assignment when material context would otherwise be lost.
- Allow proportionate maintainability work within the requested scope while preserving explicit ownership and decision boundaries.
- Capture reusable agent workflow lessons in post-mortems and route them to the appropriate tests, rules, skills, tooling, or evaluations.
- Support Codex skill discovery with `./scripts/link-skills.sh codex`, alongside Claude installation, and complete the published skill indexes.

### Fixed

- Preserve existing files and directories during skill installation; stop before linking if a target is not a symlink.
- Correct invalid `post-mortem` YAML frontmatter so the skill can be discovered by YAML-based tooling.
