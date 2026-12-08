# Skill Repository Rules

This file is the canonical project instruction source for champ-skills.

## Repository layout

Skills are organized into bucket folders under `skills/`.

- `engineering/` — debugging, review, RCA, Git workflow, orchestration, and engineering workflows
- `design/` — landing pages, UI refinement, dashboards, and data visualization
- `productivity/` — communication and workflow translation skills
- `frameworks/` — framework-specific conventions and architecture guidance
- `personal/` — personal engineering philosophies and decision-making heuristics
- `misc/` — rarely used or experimental utilities
- `in-progress/` — drafts that are not yet stable
- `deprecated/` — archived or unused skills

## Skill changes

- Follow [docs/skill-authoring.md](docs/skill-authoring.md), including the published `SKILL.md` frontmatter and line budget.
- List every published skill in the top-level and bucket README with a link to its `SKILL.md`. Keep the indexes in sync. Exclude draft and deprecated skills unless explicitly requested.
- Keep existing skill IDs and distribution paths compatible. Update `.claude-plugin/plugin.json` only when explicitly working on Claude plugin packaging or distribution.

## Engineering workflow

- Use normal skill discovery and apply `skill-router` for non-trivial engineering work. It owns precedence and skill composition.
- Apply `scope-discipline` when modifying project files. Keep changes focused and get opt-in for optional adjacent work.
- Use `git-workflow` for commit policy when committing is authorized.
